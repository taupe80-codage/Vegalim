"""
content_reports.py — Signaler une recette ou une photo (règlement sur les services numériques, art. 16 et 17).

Les avis ont leur propre signalement (routes/reviews.py). Ici, un membre
connecté signale une recette ou la photo d'une recette ; la modération
tranche et explique sa décision, que la personne reçoit en notification.

  POST /signalements                          signaler (accusé de réception en notification)
  GET  /signalements/moderation?status=open   signalements à traiter (ou closed)
  POST /signalements/moderation/{id}/decide   retirée | gardée, avec la raison

Retirer le contenu lui-même passe par les outils existants (retrait d'une
photo publiée, d'une recette publiée) : la décision enregistrée ici en garde
la trace et prévient la personne qui a signalé.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.api.routes.contributions import require_moderator
from backend.core.auth_deps import get_user
from backend.core.rate_limiter import check_rate_limit
from backend.db.models import ContentReport
from backend.db.session import get_db
from backend.services import mail_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/signalements", tags=["Signalements"])

REASONS = {
    "illegal":   "Contenu illégal",
    "copyright": "Recette ou photo copiée (droit d'auteur)",
    "personal":  "Données personnelles ou personne reconnaissable",
    "offensive": "Propos ou image choquants, haineux ou discriminatoires",
    "health":    "Information de santé dangereuse ou trompeuse",
    "wrong":     "Erreur (photo d'un autre plat, ingrédient d'origine animale…)",
    "other":     "Autre",
}
KINDS = {"recipe": "la recette", "photo": "la photo de la recette"}
DECISIONS = {"removed": "retiré ou corrigé", "kept": "laissé en ligne"}


class ReportPayload(BaseModel):
    kind:      Literal["recipe", "photo"]
    recipe_id: str = Field(min_length=1, max_length=100)
    reason:    Literal["illegal", "copyright", "personal", "offensive", "health", "wrong", "other"]
    details:   str = Field(min_length=10, max_length=2000)


class DecisionPayload(BaseModel):
    decision: Literal["removed", "kept"]
    note:     str = Field(min_length=5, max_length=1500)


def _recipe_title(recipe_id: str) -> str | None:
    from backend.core.data_io import _recipes_by_id
    r = _recipes_by_id().get(str(recipe_id))
    if r is None:
        return None
    t = r.get("titles") or {}
    return t.get("fr") or t.get("en") or t.get("original") or str(recipe_id)


def _iso(d):
    return d.isoformat() if d else None


def _serialize(r: ContentReport, *, moderator: bool = False) -> dict:
    out = {"id": r.id, "kind": r.kind, "recipe_id": r.recipe_id,
           "recipe_title": _recipe_title(r.recipe_id) or r.recipe_id,
           "reason": r.reason, "reason_label": REASONS.get(r.reason, r.reason),
           "details": r.details, "status": r.status, "decision": r.decision,
           "decision_note": r.decision_note, "created_at": _iso(r.created_at),
           "decided_at": _iso(r.decided_at)}
    if moderator:
        out["user_email"] = r.user_email
    return out


def _send(background: BackgroundTasks | None, to, subject: str, paragraphs: list[str], link=None) -> None:
    if background is not None:
        background.add_task(mail_service.send, to, subject, paragraphs, link)
    else:
        mail_service.send(to, subject, paragraphs, link)


@router.post("", status_code=201)
def create_report(payload: ReportPayload, request: Request, background: BackgroundTasks,
                  user: dict = Depends(get_user), db: Session = Depends(get_db)):
    """Signale une recette ou sa photo. Un signalement ouvert par compte et par contenu."""
    check_rate_limit(request, limit=5, window_seconds=600)
    title = _recipe_title(payload.recipe_id)
    if title is None:
        raise HTTPException(status_code=404, detail="Recette introuvable.")
    email = user["email"]
    dup = (db.query(ContentReport)
             .filter(ContentReport.user_email == email, ContentReport.kind == payload.kind,
                     ContentReport.recipe_id == payload.recipe_id, ContentReport.status == "open")
             .first())
    if dup:
        raise HTTPException(status_code=409, detail="Vous avez déjà signalé ce contenu : l'équipe le regarde.")
    r = ContentReport(kind=payload.kind, recipe_id=payload.recipe_id, reason=payload.reason,
                      details=payload.details.strip(), user_email=email, status="open")
    db.add(r)
    db.commit()
    logger.info("Signalement %s : %s %s (%s)", r.id, payload.kind, payload.recipe_id, payload.reason)

    from backend.core.config import settings
    from backend.services import notification_service
    what = f"{KINDS[payload.kind]} « {title} »"
    # Accusé de réception (art. 16, paragraphe 4)
    notification_service.push(db, email, "report.received", f"Signalement reçu : {what}",
                              "L'équipe de modération va l'examiner et vous dira ce qu'elle a décidé.",
                              f"/recette/{payload.recipe_id}")
    mod_title = f"Signalement : {what}"
    for mod in sorted(settings.admin_emails or []):
        notification_service.push(db, mod, "moderation.report", mod_title,
                                  REASONS[payload.reason], "/moderation")
    if settings.admin_emails:
        _send(background, sorted(settings.admin_emails), mod_title,
              [f"Motif : {REASONS[payload.reason]}.", payload.details.strip()],
              ("Ouvrir la modération", mail_service.app_url("/moderation")))
    return {"id": r.id, "status": r.status}


@router.get("/motifs")
def reasons():
    """Motifs de signalement proposés (clé → libellé)."""
    return {"reasons": REASONS}


@router.get("/moderation")
def moderation_list(status_filter: Literal["open", "closed"] = Query(default="open", alias="status"),
                    _mod: dict = Depends(require_moderator), db: Session = Depends(get_db)):
    """Signalements à traiter (open) ou traités (closed), les plus récents d'abord."""
    rows = (db.query(ContentReport).filter(ContentReport.status == status_filter)
              .order_by(ContentReport.created_at.desc()).limit(200).all())
    counts = {s: db.query(ContentReport).filter(ContentReport.status == s).count() for s in ("open", "closed")}
    return {"results": [_serialize(r, moderator=True) for r in rows], "counts": counts}


@router.post("/moderation/{report_id}/decide")
def decide(report_id: int, payload: DecisionPayload, background: BackgroundTasks,
           mod: dict = Depends(require_moderator), db: Session = Depends(get_db)):
    """Clôt un signalement en expliquant la décision (art. 16, paragraphe 5)."""
    r = db.get(ContentReport, report_id)
    if r is None:
        raise HTTPException(status_code=404, detail="Signalement introuvable.")
    if r.status != "open":
        raise HTTPException(status_code=409, detail="Ce signalement est déjà traité.")
    r.status = "closed"
    r.decision = payload.decision
    r.decision_note = payload.note.strip()
    r.decided_at = datetime.now(timezone.utc)
    db.commit()
    logger.info("Signalement %s clos par %s : %s", r.id, mod.get("email"), r.decision)

    if r.user_email:
        from backend.services import notification_service
        what = f"{KINDS.get(r.kind, 'le contenu')} « {_recipe_title(r.recipe_id) or r.recipe_id} »"
        subject = f"Votre signalement : contenu {DECISIONS[r.decision]}"
        notification_service.push(db, r.user_email, f"report.{r.decision}", subject,
                                  r.decision_note, f"/recette/{r.recipe_id}")
        from backend.api.routes.contributions import wants_email
        if wants_email(db, r.user_email):
            _send(background, r.user_email, subject,
                  [f"Vous avez signalé {what}. Après examen, l'équipe l'a {DECISIONS[r.decision]}.",
                   f"Raison : {r.decision_note}"],
                  ("Voir la recette", mail_service.app_url(f"/recette/{r.recipe_id}")))
    return _serialize(r, moderator=True)


def anonymize_user_reports(db: Session, email: str) -> None:
    """Suppression du compte : les signalements restent (trace de la modération), sans l'adresse."""
    db.query(ContentReport).filter(ContentReport.user_email == email).update(
        {ContentReport.user_email: None}, synchronize_session=False)
