"""Routes d'authentification — ALIM v6.

Corrections P0+P1 :
  P0 : _dev_reset_token conditionné à ALIM_ENV=development.
  P0 : threading.RLock sur le fallback mémoire _reset_tokens.
  P0 : consommation atomique du token (usage unique).
  P1.1 : tokens de reset persistés en base (PasswordResetRepository).
         Compatible multi-worker uvicorn (--workers N).
         Fallback transparent vers le store mémoire si DB indisponible.
"""
import logging
import os
import secrets
import threading
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field, field_validator

from backend.services.user_service    import create_user, authenticate, delete_user
from backend.services.profile_service import delete_profile
from backend.core.jwt_handler   import create_token
from backend.core.auth_deps     import get_user
from backend.core.rate_limiter  import check_rate_limit, client_ip
from backend.core.validators    import AdresseDejaInscrite, normalize_email
from backend.db.session         import get_db
from sqlalchemy.orm              import Session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentification"])

PASSWORD_MIN_LEN = 8
_RESET_TTL_MINUTES = int(os.getenv("RESET_TOKEN_TTL_MINUTES", "30"))

# ── Environnement ──────────────────────────────────────────────────────────────
# Source unique : settings (APP_ENV). Le jeton de reset n'est renvoyé dans la
# réponse que si APP_ENV=development est écrit EXPLICITEMENT — un déploiement
# qui oublierait APP_ENV ne doit jamais exposer ces jetons.
from backend.core.config import settings as _settings
_IS_DEV = _settings.is_explicit_development

# ── Tentative import DB pour les reset tokens ─────────────────────────────────
_RESET_DB_OK = False
try:
    from backend.db.session import db_session, is_db_available
    from backend.db.repositories import PasswordResetRepository
    _RESET_DB_OK = True
except Exception as e:
    logger.warning("auth : import PasswordResetRepository impossible (%s) — fallback mémoire", e)


# ── Fallback mémoire — actif si DB indisponible ───────────────────────────────
_reset_tokens: dict[str, dict] = {}
_reset_lock   = threading.RLock()


def _purge_expired() -> None:
    """Supprime les tokens expirés du store mémoire. Appeler sous _reset_lock."""
    now     = datetime.now(timezone.utc)
    expired = [t for t, v in _reset_tokens.items() if v["expires"] < now]
    for t in expired:
        del _reset_tokens[t]
    if expired:
        logger.debug("Tokens mémoire expirés purgés : %d", len(expired))


# ── API reset tokens (DB si dispo, sinon mémoire) ────────────────────────────

def _store_reset_token(token: str, email: str) -> None:
    if _RESET_DB_OK and is_db_available():
        with db_session() as db:
            PasswordResetRepository(db).store(token, email, _RESET_TTL_MINUTES)
        return
    # Fallback mémoire
    with _reset_lock:
        _purge_expired()
        _reset_tokens[token] = {
            "email":   email,
            "expires": datetime.now(timezone.utc) + timedelta(minutes=_RESET_TTL_MINUTES),
        }


RESET_EMAIL_COOLDOWN_MINUTES = 10


def _recent_reset_requests(email: str, minutes: int) -> int:
    """Demandes de réinitialisation pour cette adresse dans les `minutes` dernières."""
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    if _RESET_DB_OK and is_db_available():
        from backend.db.models import PasswordResetToken
        with db_session() as db:
            return (db.query(PasswordResetToken)
                      .filter(PasswordResetToken.email == email,
                              PasswordResetToken.created_at >= since).count())
    with _reset_lock:
        ttl = timedelta(minutes=_RESET_TTL_MINUTES)
        return sum(1 for e in _reset_tokens.values()
                   if e["email"] == email and e["expires"] - ttl >= since)


def _consume_reset_token(token: str) -> str | None:
    """
    Valide et consomme un token. Retourne l'email ou None si invalide/expiré.
    Usage unique garanti : le token est détruit avant tout retour.
    """
    if _RESET_DB_OK and is_db_available():
        with db_session() as db:
            return PasswordResetRepository(db).consume(token)
    # Fallback mémoire
    with _reset_lock:
        _purge_expired()
        entry = _reset_tokens.pop(token, None)
        if not entry:
            return None
        return entry["email"]


# ── Schémas Pydantic ──────────────────────────────────────────────────────────

class UserCredentials(BaseModel):
    email: EmailStr
    password: str
    name: str | None = None     # Nom d'affichage optionnel — porté par le JWT, pas stocké en DB

    @field_validator("email")
    @classmethod
    def email_normalized(cls, v: str) -> str:
        return normalize_email(v)

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if len(v) < PASSWORD_MIN_LEN:
            raise ValueError(f"Mot de passe trop court — minimum {PASSWORD_MIN_LEN} caractères")
        return v

    @field_validator("name")
    @classmethod
    def name_clean(cls, v: str | None) -> str | None:
        """Sanitise le nom d'affichage (max 80 chars, pas de HTML)."""
        if v is None:
            return None
        v = v.strip()
        if not v:
            return None
        if len(v) > 80:
            raise ValueError("Nom d'affichage trop long — maximum 80 caractères")
        # Retirer les balises HTML basiques
        import re as _re
        v = _re.sub(r"<[^>]+>", "", v).strip()
        return v or None


class RegisterRequest(UserCredentials):
    # Jeton du widget Cloudflare Turnstile (vide si l'anti-robot n'est pas configuré)
    turnstile_token: str = Field(default="", max_length=4096)
    # Case « j'ai 15 ans ou plus et j'accepte les conditions d'utilisation » :
    # 15 ans = âge du consentement numérique en France (loi Informatique et
    # Libertés, art. 45). Sans la case cochée, pas de compte.
    age_15_ou_plus: bool = False


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def email_normalized(cls, v: str) -> str:
        return normalize_email(v)


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if len(v) < PASSWORD_MIN_LEN:
            raise ValueError(f"Mot de passe trop court — minimum {PASSWORD_MIN_LEN} caractères")
        return v


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(credentials: RegisterRequest, request: Request, background: BackgroundTasks):
    """Crée un compte, envoie le lien de confirmation et retourne un token JWT.

    Le compte sert tout de suite (profil, menus, courses) ; les contributions
    publiques et la modération attendent la confirmation de l'adresse.
    """
    check_rate_limit(request, limit=5, window_seconds=600)
    if not credentials.age_15_ou_plus:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail="VEGALIM est réservé aux personnes de 15 ans et plus : cochez la case "
                                   "pour confirmer votre âge et accepter les conditions d'utilisation.")
    # Adresse du visiteur, pas celle du relais d'alwaysdata (::1) : même règle
    # que la limitation des tentatives.
    ip = client_ip(request)
    if not _verify_turnstile(credentials.turnstile_token, None if ip == "unknown" else ip):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Vérification anti-robot échouée : rechargez la page et réessayez.")
    from backend.core.legal import TERMS_VERSION
    try:
        create_user(str(credentials.email), credentials.password, terms_version=TERMS_VERSION)
    except AdresseDejaInscrite:
        # Le refus dit forcément qu'un compte existe : le compte sert dès
        # l'inscription, sans attendre la confirmation de l'adresse, donc un
        # nouveau compte reçoit un jeton et un compte existant ne peut pas en
        # recevoir. Choix assumé (comme Sciencaroma) : chaque essai coûte un
        # Turnstile et la limite de 5 par 10 minutes. La connexion, elle, ne
        # dit rien, ni par son message ni par sa durée (verifier_a_blanc).
        # Le message ne répète pas l'adresse.
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Cette adresse a déjà un compte VEGALIM : connectez-vous, ou passez "
                                   "par « Mot de passe oublié » si vous ne vous en souvenez plus.")
    except ValueError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail="Adresse e-mail invalide.")
    verification = _issue_verification(str(credentials.email), background)
    # Inclure 'name' dans le JWT si fourni — retournable via GET /auth/me sans colonne DB
    token_payload: dict = {"email": str(credentials.email)}
    if credentials.name:
        token_payload["name"] = credentials.name
    token = create_token(token_payload)
    response = {"access_token": token, "token_type": "Bearer", "email_verified": False,
                "message": "Compte créé : confirmez votre adresse avec le lien reçu par e-mail."}
    if _IS_DEV and verification:
        response["_dev_verification_token"] = verification
    return response


@router.post("/verify-email")
def verify_email(payload: VerifyEmailRequest, request: Request):
    """Confirme l'adresse avec le jeton du lien reçu par e-mail (usage unique, 48 h)."""
    check_rate_limit(request, limit=10, window_seconds=600)
    email = None
    if _RESET_DB_OK and is_db_available():
        from backend.db.repositories import EmailVerificationRepository
        with db_session() as db:
            email = EmailVerificationRepository(db).consume(payload.token)
    if not email:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Lien de confirmation invalide ou expiré : demandez-en un nouveau.")
    from backend.services.user_service import mark_email_verified
    if not mark_email_verified(email):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Lien de confirmation invalide ou expiré : demandez-en un nouveau.")
    return {"message": "Adresse confirmée.", "email": email}


@router.post("/resend-verification")
def resend_verification(request: Request, background: BackgroundTasks,
                        user: dict = Depends(get_user)):
    """Renvoie le lien de confirmation (un envoi par adresse toutes les 10 minutes)."""
    email = user["email"]
    check_rate_limit(request, limit=3, window_seconds=3600, email=f"verify:{email}")
    from backend.core.auth_deps import email_verified
    from backend.db.repositories import EmailVerificationRepository
    with db_session() as db:
        if email_verified(email, db):
            return {"message": "Adresse déjà confirmée.", "email_verified": True}
        last = EmailVerificationRepository(db).last_sent_at(email)
    response: dict = {"message": "Un nouveau lien de confirmation vient de partir.", "email_verified": False}
    if last and datetime.now(timezone.utc) - last < timedelta(minutes=RESET_EMAIL_COOLDOWN_MINUTES):
        response["message"] = "Un lien est déjà parti il y a moins de 10 minutes : vérifiez vos e-mails."
        return response
    verification = _issue_verification(email, background)
    if _IS_DEV and verification:
        response["_dev_verification_token"] = verification
    return response


@router.post("/login")
def login(credentials: UserCredentials, request: Request):
    """Authentifie un utilisateur. Retourne un token JWT Bearer."""
    check_rate_limit(request, limit=10, window_seconds=60)
    user = authenticate(str(credentials.email), credentials.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email ou mot de passe incorrect",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return {"access_token": create_token(user), "token_type": "Bearer"}


@router.get("/me")
def me(user: dict = Depends(get_user), db: Session = Depends(get_db)):
    """Retourne les informations de l'utilisateur connecté depuis son token JWT."""
    from backend.api.routes.contributions import is_moderator
    from backend.core.auth_deps import accepted_terms_version, account_plan, email_verified, is_premium
    from backend.core.legal import TERMS_VERSION
    terms = accepted_terms_version(user.get("email"), db)
    return {"email": user.get("email"), "name": user.get("name", ""),
            "email_verified": email_verified(user.get("email"), db),
            "is_moderator": is_moderator(user.get("email"), db),
            # Plan du compte : le site masque ou propose les fonctions Premium
            "plan": account_plan(user.get("email"), db),
            "is_premium": is_premium(user.get("email"), db),
            # Comptes créés avant la case d'acceptation, ou conditions modifiées
            # depuis : l'appli demande d'accepter la version en vigueur.
            "terms_version": terms, "terms_current": TERMS_VERSION,
            "terms_accepted": terms == TERMS_VERSION}


@router.post("/accept-terms")
def accept_terms(request: Request, user: dict = Depends(get_user), db: Session = Depends(get_db)):
    """Enregistre l'acceptation de la version en vigueur des conditions (et sa date)."""
    check_rate_limit(request, limit=10, window_seconds=600)
    from datetime import datetime, timezone
    from backend.core.legal import TERMS_VERSION
    from backend.core.validators import normalize_email
    from backend.db.models import User
    row = db.query(User).filter(User.email == normalize_email(user.get("email") or "")).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Compte introuvable.")
    if row.terms_version != TERMS_VERSION:
        row.terms_version = TERMS_VERSION
        row.terms_accepted_at = datetime.now(timezone.utc)
        db.commit()
        logger.info("Conditions %s acceptées : %s", TERMS_VERSION, row.email)
    return {"terms_version": TERMS_VERSION, "terms_accepted": True}


@router.delete("/account", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(user: dict = Depends(get_user)):
    """Supprime définitivement le compte (RGPD droit à l'effacement)."""
    delete_account_data(user["email"])


def delete_account_data(email: str) -> None:
    """Efface le compte et ses données, comme DELETE /auth/account.
    Sert aussi à la suppression des comptes inactifs (services/account_retention.py)."""
    user = {"email": email}
    # Recettes proposées : propositions, photos et recettes publiées retirées.
    # Photos de plats : les publiées restent avec leur pseudo, le reste est effacé.
    # Recettes modifiées enregistrées : effacées. Corrections d'ingrédients :
    # les acceptées restent (sans lien avec l'e-mail), les autres sont effacées.
    try:
        from backend.db.session import db_session
        from backend.api.routes.contributions import delete_user_contributions
        from backend.api.routes.reviews import delete_user_reviews
        with db_session() as db:
            delete_user_contributions(db, user["email"])
            delete_user_reviews(db, user["email"])
            from backend.api.routes.photo_proposals import delete_user_photos
            delete_user_photos(db, user["email"])
            from backend.api.routes.recipe_versions import delete_user_versions
            delete_user_versions(db, user["email"])
            from backend.api.routes.ingredient_corrections import delete_user_corrections
            delete_user_corrections(db, user["email"])
            from backend.api.routes.planning import delete_user_price_proposals
            delete_user_price_proposals(db, user["email"])
            from backend.api.routes.content_reports import anonymize_user_reports
            anonymize_user_reports(db, user["email"])
            from backend.db.models import Notification
            db.query(Notification).filter(Notification.user_email == user["email"]).delete()
            db.commit()
    except Exception:
        logger.warning("delete_account : recettes proposées ou avis non supprimés", exc_info=True)
    try:
        from backend.engine.reco_engine.learning import delete_history_file
        delete_history_file(user["email"])
    except Exception:
        logger.warning("delete_account : historique de repli non effacé", exc_info=True)
    delete_user(user["email"])
    delete_profile(user["email"])


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all(user: dict = Depends(get_user)):
    """Déconnecte tous les appareils : chaque jeton déjà émis est refusé."""
    from backend.services.user_service import bump_session_version
    bump_session_version(user["email"])


@router.post("/refresh")
def refresh_token(user: dict = Depends(get_user)):
    """Renouvelle un token JWT valide avant expiration."""
    from backend.services.user_service import touch_activity
    touch_activity(user["email"])      # compte utilisé : le délai d'inactivité repart
    new_token = create_token({"email": user["email"], "sv": int(user.get("sv", 0))})
    return {"access_token": new_token, "token_type": "Bearer"}


VERIFY_TTL_HOURS = 48


def _send_verification_email(email: str, token: str) -> None:
    """Lien de confirmation : ouvre l'interface, qui valide le jeton."""
    from backend.services import mail_service
    mail_service.send(
        email,
        "Confirmez votre adresse VEGALIM",
        [
            "Bienvenue sur VEGALIM. Confirmez votre adresse pour pouvoir proposer des recettes, "
            "des photos et des avis.",
            f"Le lien ci-dessous est valable {VERIFY_TTL_HOURS} heures et ne sert qu'une fois.",
            "Si vous n'avez pas créé de compte, ignorez cet e-mail : sans confirmation, "
            "le compte ne peut rien publier.",
        ],
        ("Confirmer mon adresse", mail_service.app_url(f"/?verifier={token}")),
    )


def _issue_verification(email: str, background: BackgroundTasks) -> str | None:
    """Crée un lien de confirmation (remplace le précédent) et l'envoie en tâche
    de fond. Retourne le jeton brut, ou None sans base de données."""
    if not (_RESET_DB_OK and is_db_available()):
        logger.warning("Lien de confirmation non créé (base indisponible) pour %s", email)
        return None
    from backend.db.repositories import EmailVerificationRepository
    token = secrets.token_urlsafe(32)
    with db_session() as db:
        EmailVerificationRepository(db).store(token, email, ttl_hours=VERIFY_TTL_HOURS)
    background.add_task(_send_verification_email, email, token)
    return token


def _verify_turnstile(token: str, remote_ip: str | None) -> bool:
    """Jeton Cloudflare Turnstile du formulaire d'inscription.

    Sans TURNSTILE_SECRET_KEY : contrôle désactivé (développement, tests),
    comme sur Sciencaroma. Avec la clé : refusé si le jeton manque, si
    Cloudflare le rejette ou ne répond pas en 5 s (on préfère refuser que
    bloquer un fil de traitement).
    """
    secret = os.getenv("TURNSTILE_SECRET_KEY", "").strip()
    if not secret:
        return True
    if not token:
        return False
    import json as _json
    import urllib.parse
    import urllib.request
    data = urllib.parse.urlencode({"secret": secret, "response": token,
                                   "remoteip": remote_ip or ""}).encode()
    try:
        with urllib.request.urlopen(
                "https://challenges.cloudflare.com/turnstile/v0/siteverify", data=data, timeout=5) as r:
            return bool(_json.loads(r.read() or b"{}").get("success"))
    except Exception:
        logger.exception("Vérification Turnstile impossible")
        return False


def _send_reset_email(email: str, token: str) -> None:
    """Lien de réinitialisation : ouvre l'interface sur « nouveau mot de passe »."""
    from backend.services import mail_service
    link = mail_service.app_url(f"/?reinitialiser={token}")
    mail_service.send(
        email,
        "Réinitialiser votre mot de passe VEGALIM",
        [
            "Vous avez demandé à réinitialiser le mot de passe de votre compte VEGALIM.",
            f"Le lien ci-dessous est valable {_RESET_TTL_MINUTES} minutes et ne sert qu'une fois.",
            "Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail : "
            "votre mot de passe actuel reste valable.",
        ],
        ("Choisir un nouveau mot de passe", link),
    )


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, background: BackgroundTasks):
    """
    Demande de réinitialisation de mot de passe.
    Token persisté en DB (multi-worker) avec fallback mémoire.

    Réponse identique qu'un compte existe ou non (anti-énumération).
    En développement (ALIM_ENV=development) : token inclus dans la réponse.
    En production : token à transmettre par email uniquement.
    """
    check_rate_limit(request, limit=3, window_seconds=300)
    email       = str(payload.email)
    # Un e-mail par adresse toutes les 10 minutes, quelle que soit l'IP : la
    # limite par IP seule laissait inonder la boîte d'une victime en changeant
    # d'adresse (revue de sécurité 2026-11-23). Réponse identique dans tous les cas.
    recent = _recent_reset_requests(email, minutes=RESET_EMAIL_COOLDOWN_MINUTES)
    reset_token = secrets.token_urlsafe(32)
    _store_reset_token(reset_token, email)
    # E-mail seulement si le compte existe ; la réponse reste identique
    # (anti-énumération) et l'envoi part en tâche de fond (délai constant).
    from backend.services.user_service import account_is_active
    if not recent and account_is_active(email):
        background.add_task(_send_reset_email, email, reset_token)
    logger.info("Reset token généré pour %s (db=%s dev=%s)",
                email, _RESET_DB_OK and is_db_available() if _RESET_DB_OK else False, _IS_DEV)

    response: dict = {
        "message": "Si cette adresse existe, un lien de réinitialisation a été envoyé.",
    }
    if _IS_DEV:
        response["_dev_reset_token"] = reset_token
        logger.warning("APP_ENV!=production — token de reset inclus dans la réponse (dev uniquement).")

    return response


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request):
    """
    Réinitialise le mot de passe avec un token valide.
    Consommation atomique — usage unique garanti.
    """
    check_rate_limit(request, limit=10, window_seconds=600)
    email = _consume_reset_token(payload.token)
    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Token de réinitialisation invalide ou expiré",
        )

    from backend.core.security import hash_password
    from backend.services.user_service import _use_db

    if _use_db():
        from backend.db.session import db_session as _db_session
        from backend.db.repositories import UserRepository
        with _db_session() as db:
            user = UserRepository(db).get_by_email(email)
            if user:
                user.password_hash = hash_password(payload.new_password)
                # Un jeton volé avant le changement ne doit plus servir.
                user.session_version = (user.session_version or 0) + 1
                # Le lien est arrivé dans cette boîte : l'adresse est confirmée.
                if user.email_verified_at is None:
                    user.email_verified_at = datetime.now(timezone.utc)
    else:
        from backend.services.user_service import _load, _save, _json_lock
        with _json_lock:
            users = _load()
            if email in users:
                users[email]["password"] = hash_password(payload.new_password)
                _save(users)

    logger.info("Mot de passe réinitialisé pour %s", email)
    return {"message": "Mot de passe modifié avec succès. Vous pouvez vous reconnecter."}
