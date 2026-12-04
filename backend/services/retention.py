"""
retention.py — Durées de conservation des données personnelles (RGPD art. 5-1-e).

Une seule table des durées, appliquée au démarrage de l'API puis une fois par jour
(backend/api/main.py). La politique de confidentialité doit reprendre ces valeurs.

    Donnée                                   Durée
    ──────────────────────────────────────── ──────────────────────────────────
    Historique passif (vues, passages…)      180 jours, et 500 entrées au plus
    Avis « j'aime / je n'aime pas »          durée du compte (préférences)
    Notifications dans l'appli               90 jours (et 100 par compte)
    Jetons de réinitialisation du mot de passe  jusqu'à expiration (RESET_TOKEN_TTL_MINUTES)
    Liens de confirmation d'adresse          jusqu'à expiration (48 heures)
    Compteurs de quota de l'API              2 jours
    Compte, profil, contributions            jusqu'à la suppression du compte
    Signalements traités (recette, photo)    1 an après la décision
    Sauvegardes de la base (production)      90 jours (.github/workflows/sauvegarde.yml)
    Journal d'accès alwaysdata (IP)          14 jours (Avancé > Journaux, à régler)
    Journaux de l'API                        adresses e-mail pseudonymisées (core/logger.py)

    Montage Docker (auto-hébergement, pas la production actuelle) : journal
    d'accès Caddy à IP tronquée, 14 jours (Caddyfile) ; journaux de l'API bornés
    en taille ; sauvegardes 30 jours (service « backup » de docker-compose.yml).
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

RETENTION_DAYS = {
    "history_passive": 180,
    "notifications":   90,     # = notification_service.KEEP_DAYS
    "api_quota":       2,
    "content_reports": 365,   # après la décision de la modération
}


def purge_expired_data(db) -> dict:
    """Efface ce qui a dépassé sa durée de conservation. Retourne les comptes."""
    from backend.db.models import ContentReport, Notification, RecipeHistory
    from backend.db.repositories import (
        EmailVerificationRepository, PasswordResetRepository, QuotaRepository,
        RecipeHistoryRepository,
    )

    now = datetime.now(timezone.utc)
    counts = {}

    cutoff = now - timedelta(days=RETENTION_DAYS["history_passive"])
    counts["history_passive"] = (
        db.query(RecipeHistory)
        .filter(RecipeHistory.created_at < cutoff,
                RecipeHistory.action.notin_(RecipeHistoryRepository.OPINIONS))
        .delete(synchronize_session=False)
    )

    cutoff = now - timedelta(days=RETENTION_DAYS["notifications"])
    counts["notifications"] = (
        db.query(Notification)
        .filter(Notification.created_at < cutoff)
        .delete(synchronize_session=False)
    )

    cutoff = now - timedelta(days=RETENTION_DAYS["content_reports"])
    counts["content_reports"] = (
        db.query(ContentReport)
        .filter(ContentReport.status == "closed", ContentReport.decided_at < cutoff)
        .delete(synchronize_session=False)
    )

    counts["reset_tokens"] = PasswordResetRepository(db).purge_expired()
    counts["verify_tokens"] = EmailVerificationRepository(db).purge_expired()
    counts["api_quota"] = QuotaRepository(db).purge_old(keep_days=RETENTION_DAYS["api_quota"])
    db.commit()

    if any(counts.values()):
        logger.info("Rétention : données expirées effacées %s", counts)
    return counts


def run_purge() -> dict | None:
    """Ouvre une session et purge ; ne lève jamais (base absente en mode JSON)."""
    try:
        from backend.db.session import db_session, is_db_available
        if not is_db_available():
            return None
        with db_session() as db:
            return purge_expired_data(db)
    except Exception:
        logger.warning("Rétention : purge non effectuée", exc_info=True)
        return None
