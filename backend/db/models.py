"""
models.py — Modèles SQLAlchemy pour ALIM_PROJECT_UNIFIED.

Tables migrées depuis JSON :
  - users           : comptes B2C (JWT Bearer)
  - user_profiles   : préférences utilisateurs (diet, allergies, budget…)
  - api_users       : comptes B2B (API key)
  - api_keys        : clés SHA-256 avec plans free/starter/pro
  - daily_quotas    : compteurs journaliers par clé
  - recipe_submissions : recettes proposées par les utilisateurs (modérées)
  - recipe_reviews / review_votes / review_reports : notes et commentaires
  - notifications : nouveautés affichées dans l'application (cloche)
  - recipe_versions : recettes modifiées et enregistrées par un membre
  - ingredient_corrections : corrections des fiches ingrédients (source à l'appui)

Données statiques (dataset culinaire) → restent en JSON + lru_cache.
"""
from datetime import datetime, date, timezone
from typing   import Optional

from sqlalchemy import (
    Column, String, Integer, Boolean, Date, DateTime, Float, Text,
    ForeignKey, JSON, UniqueConstraint, Index, text,
)
from backend.core.encryption import EncryptedJSON, EncryptedString
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


def as_utc(dt: datetime | None) -> datetime | None:
    """Date en UTC « aware ». SQLite rend les DateTime(timezone=True) sans
    fuseau : les comparer à datetime.now(timezone.utc) levait TypeError
    (réinitialisation du mot de passe en 500, constaté le 2026-11-21)."""
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


# ── Comptes B2C (JWT Bearer) ──────────────────────────────────────────────────

class User(Base):
    """Compte utilisateur B2C — authentification JWT Bearer."""
    __tablename__ = "users"

    email         = Column(String(254), primary_key=True, index=True)
    password_hash = Column(String(255), nullable=False)
    plan          = Column(String(20),  nullable=False, default="free",
                          server_default="free")
    is_active     = Column(Boolean,     nullable=False, default=True,
                          server_default=text("true"))
    # E-mails de suivi (statut des recettes proposées) — désactivables
    email_notifications = Column(Boolean, nullable=False, default=True,
                                 server_default=text("true"))
    # Conditions d'utilisation acceptées à l'inscription (backend/core/legal.py)
    terms_version     = Column(String(20), nullable=True)
    terms_accepted_at = Column(DateTime(timezone=True), nullable=True)
    # Date du clic sur le lien de confirmation (ou d'une réinitialisation du
    # mot de passe, qui prouve aussi l'accès à la boîte). Vide = adresse non
    # vérifiée : pas de modération, pas de contribution publique.
    email_verified_at = Column(DateTime(timezone=True), nullable=True)
    # Durée de conservation annoncée dans la politique de confidentialité : un
    # compte sans connexion depuis 3 ans est averti par e-mail, puis supprimé
    # 30 jours plus tard (services/account_retention.py, comme Sciencaroma).
    last_login_at        = Column(DateTime(timezone=True), nullable=True)
    # Version des sessions : portée par chaque jeton (« sv »). L'incrémenter
    # (mot de passe réinitialisé, « se déconnecter partout ») invalide tous les
    # jetons émis avant (revue de sécurité 2026-11-27).
    session_version      = Column(Integer, nullable=False, default=0, server_default="0")
    inactivity_warned_at = Column(DateTime(timezone=True), nullable=True)
    created_at    = Column(DateTime(timezone=True), nullable=False,
                          default=lambda: datetime.now(timezone.utc))
    updated_at    = Column(DateTime(timezone=True), nullable=False,
                          default=lambda: datetime.now(timezone.utc),
                          onupdate=lambda: datetime.now(timezone.utc))

    # Relation
    profile = relationship("UserProfile", back_populates="user",
                           uselist=False, cascade="all, delete-orphan")

    def __repr__(self):
        return f"<User email={self.email} plan={self.plan}>"


class UserProfile(Base):
    """Préférences culinaires d'un utilisateur B2C."""
    __tablename__ = "user_profiles"

    id            = Column(Integer, primary_key=True, autoincrement=True)
    user_email    = Column(String(254),
                           ForeignKey("users.email", ondelete="CASCADE"),
                           nullable=False, unique=True, index=True)
    # Régime alimentaire
    diet          = Column(String(30),  nullable=True)   # vegan, vegetarien…
    # Données structurées stockées en JSON (liste d'allergènes, préférences…)
    # Donnée de santé (allergie = état de santé pour la CNIL) : chiffrée et
    # soumise au consentement santé, comme cycle_phase et health_goal
    allergies     = Column(EncryptedJSON(), nullable=True, default=list)
    liked_ingredients   = Column(JSON, nullable=True, default=list)
    disliked_ingredients= Column(JSON, nullable=True, default=list)
    # Budget et convives
    budget        = Column(String(20),  nullable=True)   # économique/standard/confort
    servings      = Column(Integer,     nullable=True)
    # Santé — chiffrées (RGPD Art. 9 — données de catégorie spéciale)
    # 512 : un jeton Fernet dépasse 120 caractères dès 16 octets de texte clair
    cycle_phase    = Column(EncryptedString(512), nullable=True)
    health_goal    = Column(EncryptedString(512), nullable=True)
    # Consentement explicite RGPD Art. 9 (requis avant toute collecte de données de santé)
    health_consent = Column(Boolean, nullable=False, default=False,
                           server_default=text("false"))
    # Timestamps
    created_at    = Column(DateTime(timezone=True), nullable=False,
                          default=lambda: datetime.now(timezone.utc))
    updated_at    = Column(DateTime(timezone=True), nullable=False,
                          default=lambda: datetime.now(timezone.utc),
                          onupdate=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="profile")

    def to_dict(self) -> dict:
        """Retourne le profil sous forme de dict (compatible avec l'ancien format JSON)."""
        d = {}
        for field in ("diet", "allergies", "liked_ingredients",
                      "disliked_ingredients", "budget", "servings",
                      "cycle_phase", "health_goal"):
            val = getattr(self, field)
            if val is not None:
                d[field] = val
        # health_consent : toujours inclus (False par défaut — ne pas omettre)
        d["health_consent"] = bool(self.health_consent)
        return d

    def __repr__(self):
        return f"<UserProfile user={self.user_email} diet={self.diet}>"


# ── Comptes B2B (API key) ─────────────────────────────────────────────────────

class ApiUser(Base):
    """Compte utilisateur B2B — authentification par clé API."""
    __tablename__ = "api_users"

    user_id    = Column(String(36),  primary_key=True)  # UUID
    email      = Column(String(254), nullable=False, unique=True, index=True)
    plan       = Column(String(20),  nullable=False, default="free")
    is_active  = Column(Boolean,     nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False,
                       default=lambda: datetime.now(timezone.utc))

    api_keys = relationship("ApiKey", back_populates="api_user",
                            cascade="all, delete-orphan")

    def __repr__(self):
        return f"<ApiUser {self.email} plan={self.plan}>"


class ApiKey(Base):
    """Clé API SHA-256 liée à un compte B2B."""
    __tablename__ = "api_keys"

    key_hash   = Column(String(64),  primary_key=True)   # SHA-256 hex (64 chars)
    user_id    = Column(String(36),
                       ForeignKey("api_users.user_id", ondelete="CASCADE"),
                       nullable=False, index=True)
    is_active  = Column(Boolean,     nullable=False, default=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False,
                       default=lambda: datetime.now(timezone.utc))

    api_user = relationship("ApiUser", back_populates="api_keys")

    def __repr__(self):
        return f"<ApiKey hash={self.key_hash[:8]}… user={self.user_id}>"


class DailyQuota(Base):
    """Compteur de requêtes journalier par clé API."""
    __tablename__ = "daily_quotas"

    key_hash   = Column(String(64), ForeignKey("api_keys.key_hash",
                                                ondelete="CASCADE"),
                       nullable=False, primary_key=True)
    quota_date = Column(Date, nullable=False, default=date.today,
                       primary_key=True)
    count      = Column(Integer, nullable=False, default=0)

    # Unicité (clé, jour) garantie par la clé primaire composite. L'ancienne
    # UniqueConstraint identique était absorbée par la PK sous PostgreSQL et
    # faisait échouer `alembic check` (constaté le 2026-09-14).
    __table_args__ = (
        Index("ix_quota_date", "quota_date"),  # pour le nettoyage des vieux enregistrements
    )

    def __repr__(self):
        return f"<DailyQuota key={self.key_hash[:8]}… date={self.quota_date} count={self.count}>"

# ── Historique des recettes consultées (base du learning_engine) ──────────────

class RecipeHistory(Base):
    """
    Enregistre chaque interaction utilisateur avec une recette.

    Sert de source de données pour le learning_engine (v2) :
      - 1 000 interactions minimum pour démarrer la personnalisation
      - Mémorise action, score affiché et profil actif au moment de l'interaction

    Rétention : 500 entrées max par utilisateur (nettoyage via purge_old_history).
    """
    __tablename__ = "recipe_history"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    user_email = Column(String(254),
                        ForeignKey("users.email", ondelete="CASCADE"),
                        nullable=False, index=True)
    recipe_id  = Column(String(100), nullable=False, index=True)   # ids texte (« soup_… »)
    action     = Column(String(30), nullable=False, default="view")
    # Actions : view | like | dislike | plan | cook | skip
    score_shown   = Column(Integer, nullable=True)   # score affiché (0-100)
    profile_used  = Column(String(30), nullable=True) # profil adaptatif actif
    created_at    = Column(DateTime(timezone=True), nullable=False,
                          default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_history_user_date", "user_email", "created_at"),
    )

    def __repr__(self):
        return f"<RecipeHistory user={self.user_email} recipe={self.recipe_id} action={self.action}>"



# ── Tokens de réinitialisation de mot de passe ────────────────────────────────

class PasswordResetToken(Base):
    """
    Token de réinitialisation de mot de passe persisté en base.

    Remplace le dict en mémoire (_reset_tokens) dans auth.py.
    Compatible multi-worker (uvicorn --workers N) et multi-process.

    Cycle de vie :
      1. Créé par forgot_password → is_used=False
      2. Consommé par reset_password → supprimé immédiatement (usage unique)
      3. Nettoyage automatique des tokens expirés via purge_expired_tokens()

    TTL : 30 minutes (configurable via RESET_TOKEN_TTL_MINUTES).
    """
    __tablename__ = "password_reset_tokens"

    token_hash = Column(String(64),  primary_key=True)   # SHA-256 du token brut
    email      = Column(String(254), nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False,
                        default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_reset_email", "email"),
        Index("ix_reset_expires", "expires_at"),   # pour le nettoyage par batch
    )

    def is_expired(self) -> bool:
        return datetime.now(timezone.utc) > as_utc(self.expires_at)

    def __repr__(self):
        return f"<PasswordResetToken email={self.email} expires={self.expires_at}>"


class EmailVerificationToken(Base):
    """
    Lien de confirmation de l'adresse, envoyé à l'inscription (ou sur demande).

    Table distincte des jetons de réinitialisation : un lien de confirmation ne
    doit jamais pouvoir servir à changer le mot de passe, et inversement.
    Seul le hachage SHA-256 est stocké ; usage unique ; un nouveau lien
    remplace le précédent.
    """
    __tablename__ = "email_verification_tokens"

    token_hash = Column(String(64),  primary_key=True)   # SHA-256 du jeton brut
    email      = Column(String(254), ForeignKey("users.email", ondelete="CASCADE"),
                        nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False,
                        default=lambda: datetime.now(timezone.utc))

    def is_expired(self) -> bool:
        return datetime.now(timezone.utc) > as_utc(self.expires_at)


# ── Recettes proposées par les utilisateurs ───────────────────────────────────

class RecipeSubmission(Base):
    """
    Recette proposée par un utilisateur, de son brouillon à sa publication.

    Cycle de vie (status) :
      draft             → brouillon, modifiable par l'auteur
      submitted         → envoyée, en attente de relecture
      changes_requested → renvoyée à l'auteur avec un message, modifiable
      published         → publiée dans le catalogue (published_recipe_id)
      rejected          → refusée avec un motif

    `data` garde le formulaire tel que l'auteur l'a rempli (ingrédients avec
    quantité/unité saisies). La recette du catalogue est reconstruite à la
    publication (contribution_service.build_recipe).
    """
    __tablename__ = "recipe_submissions"

    id             = Column(String(36),  primary_key=True)          # UUID
    user_email     = Column(String(254),
                            ForeignKey("users.email", ondelete="CASCADE"),
                            nullable=False, index=True)
    status         = Column(String(20),  nullable=False, default="draft",
                            server_default="draft")
    title          = Column(String(120), nullable=False, default="")
    author_name    = Column(String(40),  nullable=True)              # pseudo affiché
    data           = Column(JSON, nullable=False, default=dict)
    photo_token    = Column(String(40),  nullable=True)              # nom du fichier photo
    moderator_note = Column(Text,        nullable=True)              # message à l'auteur
    moderator_email = Column(String(254), nullable=True)
    published_recipe_id = Column(String(100), nullable=True, index=True)
    created_at     = Column(DateTime(timezone=True), nullable=False,
                            default=lambda: datetime.now(timezone.utc))
    updated_at     = Column(DateTime(timezone=True), nullable=False,
                            default=lambda: datetime.now(timezone.utc),
                            onupdate=lambda: datetime.now(timezone.utc))
    submitted_at   = Column(DateTime(timezone=True), nullable=True)
    reviewed_at    = Column(DateTime(timezone=True), nullable=True)
    # Modification d'une recette déjà publiée : la version en ligne (data)
    # reste affichée tant que la révision n'est pas relue et acceptée.
    revision_data         = Column(JSON, nullable=True)
    revision_status       = Column(String(20), nullable=True)   # draft | submitted | changes_requested
    revision_photo_token  = Column(String(40), nullable=True)
    revision_submitted_at = Column(DateTime(timezone=True), nullable=True)
    # Version de la licence accordée par l'auteur au dernier envoi (core/legal.py)
    license_version       = Column(String(20), nullable=True)

    __table_args__ = (
        Index("ix_submission_status", "status", "submitted_at"),
    )

    def __repr__(self):
        return f"<RecipeSubmission {self.id} user={self.user_email} status={self.status}>"


class PhotoSubmission(Base):
    """
    Photo d'un plat du catalogue proposée par un membre.

    Cycle de vie (status) :
      submitted → en attente de relecture
      approved  → acceptée : devient la photo de la recette
                  (user_content/recipe_photos/<slug>.jpg, prioritaire sur la photo du dépôt)
      rejected  → refusée avec un motif
      replaced  → était acceptée, une photo plus récente l'a remplacée

    Compte supprimé : une photo publiée reste en ligne avec son pseudo
    (l'auteur l'a accepté en l'envoyant) ; user_email passe à NULL.
    Les autres propositions sont effacées.
    """
    __tablename__ = "photo_submissions"

    id             = Column(String(36),  primary_key=True)          # UUID
    recipe_id      = Column(String(100), nullable=False, index=True)
    recipe_slug    = Column(String(200), nullable=False)
    recipe_title   = Column(String(200), nullable=False, default="")
    user_email     = Column(String(254),
                            ForeignKey("users.email", ondelete="SET NULL"),
                            nullable=True, index=True)                # NULL : compte supprimé
    author_name    = Column(String(40),  nullable=False)              # pseudo affiché
    photo_token    = Column(String(40),  nullable=False)
    status         = Column(String(20),  nullable=False, default="submitted",
                            server_default="submitted")
    moderator_note = Column(Text,        nullable=True)
    moderator_email = Column(String(254), nullable=True)
    created_at     = Column(DateTime(timezone=True), nullable=False,
                            default=lambda: datetime.now(timezone.utc))
    reviewed_at    = Column(DateTime(timezone=True), nullable=True)
    # Version de la licence accordée à l'envoi (core/legal.py)
    license_version = Column(String(20), nullable=True)

    __table_args__ = (
        Index("ix_photo_submission_status", "status", "created_at"),
    )

    def __repr__(self):
        return f"<PhotoSubmission {self.id} recipe={self.recipe_id} status={self.status}>"


# ── Corrections des fiches ingrédients ────────────────────────────────────────

class PriceProposal(Base):
    """
    Prix d'un paquet proposé par un membre (page Courses), relu par la modération.

    Avant le 2026-11-27, la correction réécrivait aussitôt le catalogue partagé
    (×5 au plus par correction, sans relecture) : quelques comptes suffisaient à
    fausser les coûts de tout le site. Désormais seule la modération applique
    directement ; les autres propositions attendent ici.
    """
    __tablename__ = "price_proposals"

    id              = Column(String(36), primary_key=True)
    ingredient_key  = Column(String(120), nullable=False)
    package_label   = Column(String(120), nullable=False)
    old_price       = Column(Float, nullable=False)
    new_price       = Column(Float, nullable=False)
    user_email      = Column(String(254), ForeignKey("users.email", ondelete="SET NULL"), nullable=True)
    status          = Column(String(20), nullable=False, default="submitted", server_default="submitted")
    moderator_email = Column(String(254), nullable=True)
    moderator_note  = Column(Text, nullable=True)
    created_at      = Column(DateTime(timezone=True), nullable=False,
                             default=lambda: datetime.now(timezone.utc))
    reviewed_at     = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_price_proposals_status", "status"),)


class IngredientCorrection(Base):
    """
    Correction d'une valeur d'une fiche ingrédient proposée par un membre,
    source à l'appui (services/ingredient_sheet.py).

    field : clé de la valeur pour 100 g (protein_g, iron_mg…) ou « other »
    (nom, allergène, saison… : traité à la main, sans valeur appliquée).
    status : submitted → accepted (appliquée par-dessus la base, fichier
    ingredient_corrections.json) | rejected | reverted (annulée par la
    modération) | superseded (une correction plus récente du même champ).
    Compte supprimé : les corrections acceptées restent (user_email → NULL),
    les autres sont effacées.
    """
    __tablename__ = "ingredient_corrections"

    id             = Column(String(36),  primary_key=True)          # UUID
    ingredient_id  = Column(String(120), nullable=False, index=True)
    ingredient_name = Column(String(200), nullable=False)
    field          = Column(String(40),  nullable=False)
    unit           = Column(String(10),  nullable=True)
    current_value  = Column(JSON,        nullable=True)              # valeur affichée à l'envoi
    proposed_value = Column(JSON,        nullable=True)
    source_id      = Column(String(40),  nullable=True)              # code de la fiche de la base corrigée
    source_ref     = Column(String(300), nullable=False)
    source_url     = Column(String(500), nullable=True)
    comment        = Column(Text,        nullable=True)
    user_email     = Column(String(254),
                            ForeignKey("users.email", ondelete="SET NULL"),
                            nullable=True, index=True)
    status         = Column(String(20),  nullable=False, default="submitted",
                            server_default="submitted")
    moderator_note = Column(Text,        nullable=True)
    moderator_email = Column(String(254), nullable=True)
    created_at     = Column(DateTime(timezone=True), nullable=False,
                            default=lambda: datetime.now(timezone.utc))
    reviewed_at    = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_ingredient_correction_status", "status", "created_at"),
    )

    def __repr__(self):
        return f"<IngredientCorrection {self.id} {self.ingredient_id}.{self.field} status={self.status}>"


# ── Versions modifiées des recettes ───────────────────────────────────────────

class RecipeVersion(Base):
    """
    Version d'une recette modifiée et enregistrée par un membre : ingrédients
    remplacés, retirés ou ajoutés, quantités changées (services/recipe_edits.py).
    Une version par recette et par membre ; la fiche s'ouvre dessus.
    Seules les modifications sont gardées (rows) : la nutrition, le prix et les
    étapes sont recalculés à chaque affichage.
    """
    __tablename__ = "recipe_versions"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    user_email = Column(String(254), ForeignKey("users.email", ondelete="CASCADE"),
                        nullable=False, index=True)
    recipe_id  = Column(String(100), nullable=False)
    base       = Column(String(10), nullable=False, default="original",
                        server_default="original")                # original | vegan
    rows       = Column(JSON, nullable=False)
    servings   = Column(Integer, nullable=True)                   # portions affichées à l'enregistrement
    created_at = Column(DateTime(timezone=True), nullable=False,
                        default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False,
                        default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint("user_email", "recipe_id", name="uq_recipe_version_user_recipe"),
    )

    def __repr__(self):
        return f"<RecipeVersion {self.id} user={self.user_email} recipe={self.recipe_id}>"


# ── Notes et commentaires ─────────────────────────────────────────────────────

class RecipeReview(Base):
    """
    Avis d'un utilisateur sur une recette (catalogue ou communauté) : une note
    de 1 à 5, un commentaire facultatif. Un seul avis par compte et par recette
    (il se modifie). Masqué par la modération ou après 3 signalements.
    """
    __tablename__ = "recipe_reviews"

    id            = Column(Integer, primary_key=True, autoincrement=True)
    recipe_id     = Column(String(100), nullable=False, index=True)
    user_email    = Column(String(254),
                           ForeignKey("users.email", ondelete="CASCADE"),
                           nullable=False, index=True)
    author_name   = Column(String(40), nullable=False)
    rating        = Column(Integer, nullable=False)
    comment       = Column(Text, nullable=True)
    made_it       = Column(Boolean, nullable=False, default=False)
    status        = Column(String(20), nullable=False, default="visible")   # visible | hidden
    helpful_count = Column(Integer, nullable=False, default=0)
    report_count  = Column(Integer, nullable=False, default=0)
    # Réponse de l'auteur d'une recette proposée (une par avis, modifiable)
    author_reply    = Column(Text, nullable=True)
    author_reply_at = Column(DateTime(timezone=True), nullable=True)
    created_at    = Column(DateTime(timezone=True), nullable=False,
                           default=lambda: datetime.now(timezone.utc))
    updated_at    = Column(DateTime(timezone=True), nullable=False,
                           default=lambda: datetime.now(timezone.utc),
                           onupdate=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint("recipe_id", "user_email", name="uq_review_recipe_user"),
        Index("ix_review_recipe_status", "recipe_id", "status"),
    )

    def __repr__(self):
        return f"<RecipeReview {self.id} recipe={self.recipe_id} rating={self.rating}>"


class ReviewVote(Base):
    """« Cet avis m'a été utile » — un vote par compte et par avis."""
    __tablename__ = "review_votes"

    review_id  = Column(Integer, ForeignKey("recipe_reviews.id", ondelete="CASCADE"), primary_key=True)
    user_email = Column(String(254), ForeignKey("users.email", ondelete="CASCADE"), primary_key=True)
    created_at = Column(DateTime(timezone=True), nullable=False,
                        default=lambda: datetime.now(timezone.utc))


class ReviewReport(Base):
    """Signalement d'un avis (un par compte et par avis)."""
    __tablename__ = "review_reports"

    review_id  = Column(Integer, ForeignKey("recipe_reviews.id", ondelete="CASCADE"), primary_key=True)
    user_email = Column(String(254), ForeignKey("users.email", ondelete="CASCADE"), primary_key=True)
    reason     = Column(String(30), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False,
                        default=lambda: datetime.now(timezone.utc))


# ── Signalements de recettes et de photos (DSA art. 16 et 17) ─────────────────

class ContentReport(Base):
    """Signalement d'une recette ou de sa photo, et décision motivée de la modération."""
    __tablename__ = "content_reports"

    id            = Column(Integer, primary_key=True, autoincrement=True)
    kind          = Column(String(10), nullable=False)          # recipe | photo
    recipe_id     = Column(String(100), nullable=False, index=True)
    reason        = Column(String(30), nullable=False)
    details       = Column(Text, nullable=False)
    # NULL après la suppression du compte : la trace de la modération reste
    user_email    = Column(String(254), ForeignKey("users.email", ondelete="SET NULL"), nullable=True, index=True)
    status        = Column(String(20), nullable=False, default="open")   # open | closed
    decision      = Column(String(20), nullable=True)           # removed | kept
    decision_note = Column(Text, nullable=True)
    created_at    = Column(DateTime(timezone=True), nullable=False,
                           default=lambda: datetime.now(timezone.utc))
    decided_at    = Column(DateTime(timezone=True), nullable=True)


# ── Notifications dans l'application ──────────────────────────────────────────

class Notification(Base):
    """
    Nouveauté affichée sous la cloche de la barre de navigation : décision de
    la modération, nouvel avis sur ma recette, réponse de l'auteur, recette à
    relire (modération). Envoyée en plus de l'e-mail, même sans SMTP.
    100 notifications gardées par compte, 90 jours au plus.
    """
    __tablename__ = "notifications"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    user_email = Column(String(254), ForeignKey("users.email", ondelete="CASCADE"),
                        nullable=False, index=True)
    kind       = Column(String(40), nullable=False)
    title      = Column(String(200), nullable=False)
    body       = Column(Text, nullable=True)
    link       = Column(String(300), nullable=True)      # route de l'interface (« /recette/… »)
    created_at = Column(DateTime(timezone=True), nullable=False,
                        default=lambda: datetime.now(timezone.utc))
    read_at    = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_notification_user_read", "user_email", "read_at"),
    )
