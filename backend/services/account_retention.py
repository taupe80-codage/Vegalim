"""
account_retention.py — Durée de conservation des comptes (politique de confidentialité).

Même règle que Sciencaroma, sur la recommandation de la CNIL :
  1. compte sans connexion depuis 3 ans, jamais averti  → e-mail d'avertissement ;
  2. averti depuis plus de 30 jours, toujours inactif    → suppression complète
     (mêmes effacements que DELETE /auth/account).
Une connexion entre les deux (ou un jeton renouvelé) remet last_login_at à jour
et efface l'avertissement : le compte sort du lot.

Les comptes antérieurs à last_login_at (migration c0d1e2f3a4b5) n'ont pas
d'historique de connexion : leur date de création fait foi.

Déclenché chaque mois par .github/workflows/purge-comptes-inactifs.yml via
POST /admin/purge-inactive. Simulation par défaut : rien n'est envoyé ni
supprimé sans dry_run=false explicite.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

INACTIVITE_ANS = 3
DELAI_APRES_AVERTISSEMENT_JOURS = 30


def _send_warning(email: str) -> None:
    from backend.services import mail_service
    mail_service.send(
        email,
        "Votre compte VEGALIM sera supprimé dans 30 jours",
        [
            f"Vous ne vous êtes pas connecté à VEGALIM depuis {INACTIVITE_ANS} ans. Comme l'annonce "
            "notre politique de confidentialité, les comptes inactifs sont supprimés.",
            f"Sans connexion d'ici {DELAI_APRES_AVERTISSEMENT_JOURS} jours, votre compte et les données "
            "qui y sont liées seront effacés. Les photos que vous avez publiées restent en ligne "
            "sous votre pseudo.",
            "Pour garder votre compte, il suffit de vous connecter une fois.",
        ],
        ("Me connecter", mail_service.app_url("/")),
    )


def purge_inactive(dry_run: bool = True, now: datetime | None = None) -> dict:
    """Applique la durée de conservation. Retourne le nombre d'avertis et de supprimés."""
    from sqlalchemy import func
    from backend.db.models import User
    from backend.db.session import db_session

    now = now or datetime.now(timezone.utc)
    seuil_inactivite = now - timedelta(days=365 * INACTIVITE_ANS)
    seuil_suppression = now - timedelta(days=DELAI_APRES_AVERTISSEMENT_JOURS)
    derniere_activite = func.coalesce(User.last_login_at, User.created_at)

    with db_session() as db:
        a_avertir = [e for (e,) in db.query(User.email).filter(
            derniere_activite < seuil_inactivite, User.inactivity_warned_at.is_(None))]
        a_supprimer = [e for (e,) in db.query(User.email).filter(
            derniere_activite < seuil_inactivite,
            User.inactivity_warned_at.isnot(None),
            User.inactivity_warned_at < seuil_suppression)]
        if not dry_run and a_avertir:
            (db.query(User).filter(User.email.in_(a_avertir))
               .update({User.inactivity_warned_at: now}, synchronize_session=False))

    if not dry_run:
        for email in a_avertir:
            try:
                _send_warning(email)
            except Exception:
                logger.exception("Avertissement d'inactivité non envoyé à %s", email)
        from backend.api.routes.auth import delete_account_data
        for email in a_supprimer:
            delete_account_data(email)
        logger.info("Comptes inactifs : %d avertis, %d supprimés", len(a_avertir), len(a_supprimer))

    return {
        "simulation": dry_run,
        "seuil_inactivite": seuil_inactivite.isoformat(),
        "avertis": len(a_avertir),
        "supprimes": len(a_supprimer),
        "remarque": ("Simulation : aucun e-mail envoyé, aucun compte supprimé. "
                     "Relancer avec dry_run=false pour appliquer.") if dry_run else "Appliqué.",
    }
