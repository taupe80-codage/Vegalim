import logging
logger = logging.getLogger(__name__)

"""Routes profil utilisateur — repris de clean_pro."""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from backend.core.auth_deps     import get_user
from backend.services.profile_service import set_profile, get_profile, delete_profile

router = APIRouter(prefix="/profil", tags=["Profil"])
# Import depuis validators (source unique — évite la duplication avec ALLOWED_DIETS)
from backend.core.validators import ALLOWED_DIETS as DIETS_VALIDES, normalize_diet

class ProfileUpdate(BaseModel):
    diet: str | None = None
    goal: str | None = None
    allergies: list[str] | None = None

@router.get("/")
def read_profile(user: dict = Depends(get_user)):
    """Retourne le profil de l'utilisateur connecté."""
    return get_profile(user["email"])

@router.post("/update")
def update_profile(update: ProfileUpdate, user: dict = Depends(get_user)):
    """Met à jour le profil (régime, allergies, objectifs santé)."""
    if update.diet and update.diet.lower() not in DIETS_VALIDES:
        raise HTTPException(status_code=400,
            detail=f"Régime invalide. Valeurs : {sorted(DIETS_VALIDES)}")
    data = update.model_dump(exclude_none=True)
    if update.diet:
        # Normaliser vers la clé canonique (ex: "sans_gluten" → "gluten_free")
        # pour que le profil stocke toujours la forme canonique.
        data["diet"] = normalize_diet(update.diet)
    # Sanitiser les champs texte libres
    from backend.core.validators import sanitize_text
    # Note : 'goal' est l'alias de 'health_goal' dans ProfileUpdate — les deux sont sanitisés
    for field in ("cycle_phase", "health_goal", "goal"):
        if field in data and data[field]:
            try:
                data[field] = sanitize_text(data[field], max_length=120)
            except ValueError as e:
                raise HTTPException(status_code=422, detail=str(e))
    # RGPD Art. 9 — données de santé nécessitent un consentement explicite
    profile_current = get_profile(user["email"])
    # 'goal' est l'alias de 'health_goal' envoyé par ProfileUpdate — inclus dans le guard
    # Une valeur vide efface la donnée : ce n'est pas une donnée de santé.
    # Allergies : données de santé pour la CNIL (une allergie révèle un état de
    # santé) — sous le même consentement depuis le 2026-11-27.
    health_fields   = {"cycle_phase", "health_goal", "goal", "allergies"}
    if any(data.get(f) for f in health_fields) and not profile_current.get("health_consent"):
        raise HTTPException(
            status_code=403,
            detail="Consentement santé requis. Appelez PATCH /profil/consent d'abord."
        )
    updated = set_profile(user["email"], data)
    return {"message": "Profil mis à jour", "profile": updated}

@router.delete("/", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile_route(user: dict = Depends(get_user)):
    """Supprime le profil utilisateur. Retourne 204."""
    delete_profile(user["email"])


# ── Routes learning ───────────────────────────────────────────────────────────

class InteractionPayload(BaseModel):
    recipe_id:    str            # ex. « pasta_lasagnes_vegan_412e90 »
    action:       str = "view"   # view | like | dislike | unlike | undislike | plan | cook | skip
    score_shown:  float | None = None
    profile_used: str   | None = None


@router.post("/interaction", status_code=status.HTTP_204_NO_CONTENT)
def record_interaction(payload: InteractionPayload,
                       user: dict = Depends(get_user)):
    """
    Enregistre une interaction utilisateur avec une recette.
    Alimente le moteur de personnalisation pour les recommandations futures.

    Actions valides : view | like | dislike | unlike | undislike | plan | cook | skip
    (like/dislike remplacent l'avis précédent ; unlike/undislike le retirent)
    """
    VALID_ACTIONS = {"view", "like", "dislike", "unlike", "undislike", "plan", "cook", "skip"}
    if payload.action not in VALID_ACTIONS:
        raise HTTPException(status_code=400,
            detail=f"Action invalide. Valeurs : {sorted(VALID_ACTIONS)}")
    # recipe_id était typé int alors que les identifiants sont textuels :
    # toutes les interactions répondaient 422 (constaté le 2026-09-14).
    from backend.core.data_io import load_recipes
    if not any(r.get("id") == payload.recipe_id for r in load_recipes()):
        raise HTTPException(status_code=404, detail="Recette inconnue")

    try:
        from backend.services.interaction_service import save_interaction
    except ImportError:
        logger.warning("record_interaction: interaction_service indisponible — interaction non enregistrée")
        return
    save_interaction(
        email        = user["email"],
        recipe_id    = payload.recipe_id,
        action       = payload.action,
        score_shown  = payload.score_shown,
        profile_used = payload.profile_used,
    )


@router.get("/likes")
def list_likes(user: dict = Depends(get_user)):
    """Recettes likées (favoris du compte), de la plus récente à la plus ancienne."""
    from backend.services.interaction_service import load_history
    history = load_history(user["email"])
    order = history.get("liked_order") or sorted(history.get("liked", set()))
    return {"liked": list(order)}


@router.get("/learning")
def get_learning_stats(user: dict = Depends(get_user)):
    """
    Retourne les statistiques de personnalisation de l'utilisateur.

    Inclut le nombre de likes/dislikes, les préférences déduites
    et si la personnalisation est active.
    """
    try:
        from backend.services.interaction_service import get_user_stats
    except ImportError:
        raise HTTPException(status_code=503, detail="Service de personnalisation indisponible")
    return get_user_stats(user["email"])

class ConsentUpdate(BaseModel):
    health_consent: bool = Field(
        ...,
        description="Consentement explicite pour stocker données de santé (objectif, allergies, cycle)"
    )


@router.patch("/consent", status_code=200)
def update_consent(payload: ConsentUpdate, user: dict = Depends(get_user)):
    """
    Active ou révoque le consentement pour le traitement des données de santé.

    Conformément au RGPD Article 9, les données relatives à la santé (cycle_phase,
    health_goal) ne peuvent être stockées qu'avec un consentement explicite.
    Si health_consent=False, ces champs sont effacés du profil.
    """
    email = user["email"]

    if not payload.health_consent:
        # Révoquer → effacer les données de santé. set_profile fusionne :
        # retirer les clés du dict ne les effaçait pas, il faut les mettre à None
        # ('goal' : ancien nom JSON de health_goal).
        updates = {"health_consent": False, "cycle_phase": None,
                   "health_goal": None, "goal": None, "allergies": []}
    else:
        updates = {"health_consent": True}

    updated = set_profile(email, updates)
    return {
        "health_consent": updated.get("health_consent", False),
        "message": (
            "Consentement santé accordé — données de santé activées."
            if payload.health_consent else
            "Consentement santé révoqué — données de santé effacées."
        ),
    }

@router.get("/export")
def export_profile(user: dict = Depends(get_user)):
    """
    Export complet des données personnelles (RGPD Art. 15 — droit d'accès).

    Retourne en JSON toutes les données associées au compte :
    profil, historique d'interactions, préférences apprises.
    """
    email   = user["email"]
    profile = get_profile(email)

    # Historique des interactions
    history_data = {}
    try:
        from backend.services.interaction_service import load_history, get_user_stats
        history = load_history(email)
        stats   = get_user_stats(email)
        history_data = {
            "liked_count":    len(history.get("liked", set())),
            "disliked_count": len(history.get("disliked", set())),
            "viewed_count":   len(history.get("viewed", set())),
            "personalization_active": stats.get("personalization_active", False),
        }
    except Exception:
        logger.warning("export_profile : erreur ignorée (repli)", exc_info=True)

    # Recettes proposées (brouillons, envoyées, publiées) et avis donnés
    contributions, reviews, notifications = [], [], []
    account, history_items, photos, corrections, versions, reports = {}, [], [], [], [], []
    prices = []

    def _iso(d):
        return d.isoformat() if d else None

    try:
        from backend.db.session import db_session
        from backend.db.models import (
            RecipeSubmission, RecipeReview, Notification, User, RecipeHistory,
            PhotoSubmission, IngredientCorrection, RecipeVersion, ContentReport,
            PriceProposal,
        )
        with db_session() as db:
            u = db.get(User, email)
            if u is not None:
                account = {"created_at": _iso(u.created_at), "plan": u.plan,
                           "email_notifications": u.email_notifications,
                           "email_verified_at": _iso(u.email_verified_at),
                           "last_login_at": _iso(u.last_login_at),
                           "terms_version": u.terms_version,
                           "terms_accepted_at": _iso(u.terms_accepted_at)}
            for h in (db.query(RecipeHistory).filter(RecipeHistory.user_email == email)
                        .order_by(RecipeHistory.created_at.desc()).all()):
                history_items.append({"recipe_id": h.recipe_id, "action": h.action,
                                      "created_at": _iso(h.created_at)})
            for ph in db.query(PhotoSubmission).filter(PhotoSubmission.user_email == email).all():
                photos.append({"recipe_id": ph.recipe_id, "author_name": ph.author_name,
                               "status": ph.status, "license_version": ph.license_version,
                               "created_at": _iso(ph.created_at)})
            for c in db.query(IngredientCorrection).filter(IngredientCorrection.user_email == email).all():
                corrections.append({"ingredient_id": c.ingredient_id, "field": c.field,
                                    "proposed_value": c.proposed_value, "source_ref": c.source_ref,
                                    "comment": c.comment, "status": c.status,
                                    "created_at": _iso(c.created_at)})
            for p in db.query(PriceProposal).filter(PriceProposal.user_email == email).all():
                prices.append({"ingredient_key": p.ingredient_key, "package_label": p.package_label,
                               "old_price": p.old_price, "new_price": p.new_price,
                               "status": p.status, "moderator_note": p.moderator_note,
                               "created_at": _iso(p.created_at)})
            for r in db.query(ContentReport).filter(ContentReport.user_email == email).all():
                reports.append({"kind": r.kind, "recipe_id": r.recipe_id, "reason": r.reason,
                                "details": r.details, "status": r.status, "decision": r.decision,
                                "decision_note": r.decision_note, "created_at": _iso(r.created_at)})
            for v in db.query(RecipeVersion).filter(RecipeVersion.user_email == email).all():
                versions.append({"recipe_id": v.recipe_id, "base": v.base, "rows": v.rows,
                                 "servings": v.servings, "updated_at": _iso(v.updated_at)})
            for n in db.query(Notification).filter(Notification.user_email == email).all():
                notifications.append({"title": n.title, "body": n.body, "kind": n.kind,
                                      "created_at": n.created_at.isoformat() if n.created_at else None,
                                      "read": n.read_at is not None})
            for r in db.query(RecipeReview).filter(RecipeReview.user_email == email).all():
                reviews.append({
                    "recipe_id": r.recipe_id, "rating": r.rating, "comment": r.comment,
                    "made_it": r.made_it, "author_name": r.author_name, "status": r.status,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                })
            for s in db.query(RecipeSubmission).filter(RecipeSubmission.user_email == email).all():
                contributions.append({
                    "id": s.id, "status": s.status, "title": s.title,
                    "author_name": s.author_name, "data": s.data,
                    "moderator_note": s.moderator_note,
                    "published_recipe_id": s.published_recipe_id,
                    "license_version": s.license_version,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                })
    except Exception:
        logger.warning("export_profile : recettes proposées ou avis non exportés", exc_info=True)

    import datetime
    return {
        "export_date":  datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "email":        email,
        "account":      account,
        "profile":      profile,
        "interactions": history_data,
        "history":      history_items,
        "contributions": contributions,
        "photos":       photos,
        "ingredient_corrections": corrections,
        "price_proposals": prices,
        "recipe_versions": versions,
        "content_reports": reports,
        "reviews":      reviews,
        "notifications": notifications,
        "local_data": ("La phase du cycle et le mode ménopause restent dans votre "
                       "navigateur : le serveur ne les connaît pas."),
        "rights": {
            "rectification": "Mon profil, ou « Mes recettes » pour vos contributions",
            "erasure":       "Mon profil > Supprimer mon compte",
            "portability":   "Ce fichier JSON constitue l'export de portabilité",
            "contact":       "Voir la page Mentions légales du site",
        },
    }

@router.get("/export/csv")
def export_profile_csv(user: dict = Depends(get_user)):
    """
    Export CSV des données personnelles (RGPD Art. 20 — portabilité).

    Retourne un fichier CSV téléchargeable avec le profil et l'historique.
    Complément de GET /profil/export (JSON).
    """
    import csv, io, datetime
    email   = user["email"]
    profile = get_profile(email)

    history_data = {}
    try:
        from backend.services.interaction_service import load_history
        history      = load_history(email)
        history_data = {
            "liked_count":    len(history.get("liked", set())),
            "disliked_count": len(history.get("disliked", set())),
            "viewed_count":   len(history.get("viewed", set())),
        }
    except Exception:
        logger.warning("export_profile_csv : erreur ignorée (repli)", exc_info=True)

    # Construire le CSV
    output  = io.StringIO()
    writer  = csv.writer(output)

    writer.writerow(["# Export VEGALIM — Données personnelles"])
    writer.writerow(["# Date", datetime.datetime.now(datetime.timezone.utc).isoformat()])
    writer.writerow(["# Email", email])
    writer.writerow([])

    writer.writerow(["=== PROFIL ==="])
    writer.writerow(["Champ", "Valeur"])
    for k, v in profile.items():
        writer.writerow([k, v])
    writer.writerow([])

    writer.writerow(["=== STATISTIQUES ==="])
    writer.writerow(["Métrique", "Valeur"])
    for k, v in history_data.items():
        writer.writerow([k, v])
    writer.writerow([])

    writer.writerow(["=== DROITS RGPD ==="])
    writer.writerow(["Rectification", "POST /profil/update"])
    writer.writerow(["Effacement",    "DELETE /profil/ ou DELETE /auth/account"])
    writer.writerow(["Contact",       "privacy@alim-platform.com"])

    csv_content = output.getvalue()

    from fastapi.responses import Response
    return Response(
        content    = csv_content,
        media_type = "text/csv",
        headers    = {
            "Content-Disposition": f'attachment; filename="alim_export_{email}.csv"',
            "X-Export-Format": "csv",
        }
    )
