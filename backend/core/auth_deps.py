"""
auth_deps.py — Source unique des dépendances d'authentification.

Tous les composants d'auth sont ici. Les routes importent UNIQUEMENT depuis ce module.
deps.py contient uniquement les helpers non-auth (get_db, etc.).

Niveaux d'accès :
    get_user()           → JWT obligatoire  (plan free+)
    get_premium_user()   → JWT + compte Premium (402 sinon)
    get_optional_user()  → JWT optionnel    (public avec personnalisation si connecté)
    require_api_key()    → API key B2B      (plan starter+)
    require_admin()      → API key + email dans ADMIN_EMAILS (routes /admin)
    require_feature(f)   → API key + plan   (feature gate)
"""
import logging
import os
from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from backend.db.session import get_db
from backend.core.jwt_handler import verify_token

logger = logging.getLogger(__name__)


# ── JWT Bearer — obligatoire ──────────────────────────────────────────────────

def get_user(authorization: Optional[str] = Header(default=None)) -> dict:
    """
    Extrait l'utilisateur depuis Authorization: Bearer <token>.
    Lève 401 si token absent ou invalide (un Header(...) obligatoire renvoyait
    422 « champ manquant » quand l'en-tête était absent).
    """
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentification requise",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = authorization.removeprefix("Bearer ").strip()
    data  = _normalized(verify_token(token))
    if not data or not _account_active(data):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalide ou expiré",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return data


def _normalized(claims: dict | None) -> dict | None:
    """E-mail du jeton ramené en minuscules : un jeton émis avant la
    normalisation (« Admin@x.fr ») désigne le même compte et ne doit plus être
    traité comme une adresse distincte par les contrôles de droits."""
    if claims and claims.get("email"):
        from backend.core.validators import normalize_email
        claims = {**claims, "email": normalize_email(claims["email"])}
    return claims


def _account_active(claims: dict) -> bool:
    """Jeton signé valide ET compte toujours existant (supprimé → refusé) ET
    version de session à jour (mot de passe changé → anciens jetons refusés)."""
    from backend.services.user_service import account_is_active
    try:
        sv = int(claims.get("sv", 0))
    except (TypeError, ValueError):
        return False
    return account_is_active(str(claims.get("email") or ""), sv=sv)


# ── JWT Bearer — optionnel (CDC_06 plan freemium) ─────────────────────────────

def get_optional_user(authorization: Optional[str] = Header(default=None)) -> dict | None:
    """
    Auth optionnelle — retourne l'utilisateur si connecté, None sinon.

    Routes accessibles sans compte (CDC_06) : la personnalisation s'active
    automatiquement dès qu'un token valide est fourni.

    Usage :
        @router.post("/recherche")
        def recherche(user: dict | None = Depends(get_optional_user)):
            email = user["email"] if user else None
    """
    if not authorization:
        return None
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        return None
    try:
        data = _normalized(verify_token(token))
        return data if data and _account_active(data) else None
    except Exception:
        return None


# ── API key B2B ───────────────────────────────────────────────────────────────

def require_api_key(x_api_key: Optional[str] = Header(default=None)) -> dict:
    """
    Valide une clé API B2B.
    Délègue à api_key_service (DB-first, fallback JSON).
    Lève 401 si absente/invalide, 403 si désactivée, 429 si quota dépassé.
    """
    from backend.services.api_key_service import validate_key
    user = validate_key(x_api_key) if x_api_key else None
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Clé API invalide ou absente",
        )
    if not user.get("is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Clé API désactivée",
        )
    return user


# ── Administration ────────────────────────────────────────────────────────────

def require_admin(user: dict = Depends(require_api_key)) -> dict:
    """
    Routes /admin/* : clé API valide ET email propriétaire listé dans
    ADMIN_EMAILS. Une simple clé B2B (même plan free) permettait auparavant
    de relancer le pipeline et de réécrire recipes.json.
    """
    from backend.core.config import settings
    email = str(user.get("email", "")).lower()
    if not settings.admin_emails:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administration désactivée (ADMIN_EMAILS non configuré)",
        )
    if email not in settings.admin_emails:
        logger.warning("Accès admin refusé pour %s", email or "<clé sans email>")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accès administrateur requis")
    return user


# ── Adresse vérifiée (contributions publiques, modération) ────────────────────

UNVERIFIED_DETAIL = ("Adresse e-mail à confirmer : cliquez sur le lien reçu à l'inscription "
                     "(un nouveau lien peut être demandé depuis votre compte).")


def email_verified(email: str | None, db: Session) -> bool:
    """L'adresse a-t-elle été confirmée (lien reçu ou mot de passe réinitialisé) ?"""
    from backend.core.validators import normalize_email
    from backend.db.models import User
    if not email:
        return False
    row = db.query(User.email_verified_at).filter(User.email == normalize_email(email)).first()
    return bool(row and row[0])


def accepted_terms_version(email: str | None, db: Session) -> str | None:
    """Version des conditions d'utilisation acceptée par ce compte (None : aucune)."""
    from backend.core.validators import normalize_email
    from backend.db.models import User
    if not email:
        return None
    row = db.query(User.terms_version).filter(User.email == normalize_email(email)).first()
    return row[0] if row else None


def get_verified_user(user: dict = Depends(get_user), db: Session = Depends(get_db)) -> dict:
    """
    Comme get_user, mais refuse (403) une adresse non confirmée.

    Sert aux écritures visibles par les autres ou qui changent les données
    communes : propositions de recettes et de photos, avis, corrections
    d'ingrédients, prix. Sans confirmation, n'importe qui pouvait créer des
    comptes au nom d'autrui et publier, ou faire envoyer des e-mails, à leur
    place (revue de sécurité 2026-11-27).
    """
    if not email_verified(user.get("email"), db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=UNVERIFIED_DETAIL)
    return user


# ── Compte Premium (site grand public) ────────────────────────────────────────
#
# Trois niveaux (décision du 2026-12-05) :
#   sans compte     → accueil, recherche, fiches recettes et ingrédients ;
#   compte gratuit  → + profil, favoris, Mon frigo, avis et propositions ;
#   compte Premium  → tout le reste (planning, courses, nutrition, cycle,
#                     version vegan, versions modifiées, recommandations…).
# Le paiement n'est pas encore branché : le plan s'active à la main
# (backend/scripts/set_plan.py). Les modérateurs ont tout, pour relire le site.

PREMIUM_PLANS = frozenset({"premium", "famille"})
PREMIUM_DETAIL = "Fonction réservée au compte Premium."


def account_plan(email: str | None, db: Session) -> str:
    """Plan du compte (« free » par défaut, ou si le compte est introuvable)."""
    from backend.core.validators import normalize_email
    from backend.db.models import User
    if not email:
        return "free"
    row = db.query(User.plan).filter(User.email == normalize_email(email)).first()
    return (row[0] if row and row[0] else "free")


def is_premium(email: str | None, db: Session) -> bool:
    """Le compte a-t-il accès aux fonctions Premium ?"""
    if account_plan(email, db) in PREMIUM_PLANS:
        return True
    from backend.api.routes.contributions import is_moderator
    return is_moderator(email, db)


def get_premium_user(user: dict = Depends(get_user), db: Session = Depends(get_db)) -> dict:
    """
    Comme get_user, mais refuse (402) un compte sans Premium.

    402 plutôt que 403 : le site distingue « pas le droit » de « fonction
    payante » et propose alors la page Premium au lieu d'un message d'erreur.
    """
    if not is_premium(user.get("email"), db):
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail=PREMIUM_DETAIL)
    return user


# ── Feature gate (plan payant) ────────────────────────────────────────────────

def require_feature(feature: str):
    """
    Factory Depends : exige qu'un utilisateur API ait accès à une feature.

    Usage :
        @router.get("/mealplan")
        def mealplan(_user = Depends(require_feature("mealplan"))):
    """
    from backend.engine.auth_middleware import PLANS

    def _check(user: dict = Depends(require_api_key)) -> dict:
        plan = user.get("plan", "free")
        plan_cfg = PLANS.get(plan, PLANS["free"])
        if not plan_cfg["features"].get(feature, False):
            needed = [p for p, cfg in PLANS.items() if cfg["features"].get(feature)]
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Feature '{feature}' non disponible avec le plan '{plan}'. "
                       f"Plans requis : {', '.join(needed)}.",
            )
        return user

    return Depends(_check)


# ── Classe APIUser (compat) ───────────────────────────────────────────────────

class APIUser:
    """Représentation d'un utilisateur API B2B (compatibilité auth_middleware)."""
    def __init__(self, user_id: str, email: str, plan: str = "free"):
        self.user_id = user_id
        self.email   = email
        self.plan    = plan


__all__ = [
    "get_user",
    "get_optional_user",
    "get_premium_user",
    "is_premium",
    "require_api_key",
    "require_feature",
    "APIUser",
]
