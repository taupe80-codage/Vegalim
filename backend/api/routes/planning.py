"""
Routes plan repas, liste de courses, saisonnalité.

MIGRATION étape 3 — imports obsolètes remplacés :
  meal_planner.generate_weekly_plan   → planning_engine.planner.generate_plan
  meal_planner.rank_recipes           → conservé via compat (non migré)
  meal_planner._filter_diet           → planning_engine : filtrage via filter_service
  shopping_engine.generate_shopping_list → planning_engine.shopping.shopping_list
  seasonality_engine.ingredients_in_season → rule_engine.seasonality.seasonal_ingredients
"""
import logging
logger = logging.getLogger(__name__)

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional, List

from backend.core.auth_deps import get_optional_user, get_user, get_verified_user
from backend.db.session import get_db
from backend.api.routes.contributions import require_moderator

router = APIRouter(prefix="/planning", tags=["Planification"])


# ── Modèles Pydantic ──────────────────────────────────────────────────────────

class MealPlanExportRequest(BaseModel):
    plan:       dict          = Field(..., description="Plan hebdo {lundi:{lunch:{id,title}}}")
    start_date: Optional[str] = Field(default=None, description="Date ISO YYYY-MM-DD")


class ShoppingListRequest(BaseModel):
    plan: dict = Field(..., description="Plan hebdo {lundi:{lunch:{id,title}}}")


class ShoppingFromRecipesRequest(BaseModel):
    recipe_ids: List[str] = Field(..., description="Liste d'IDs de recettes")
    eco:        bool      = Field(default=False, description="Marquer les reutilisations")


class DiversityScoreRequest(BaseModel):
    plan: dict = Field(..., description="Plan hebdo {lundi:{lunch:{id,title}}}")


class MealPlanReplaceRequest(BaseModel):
    plan:        dict              = Field(..., description="Plan hebdo existant")
    day:         str               = Field(..., description="Jour : monday|tuesday|…")
    slot:        str               = Field(..., description="Repas : lunch|dinner|breakfast")
    exclude_ids: Optional[List[str]] = Field(default=None)
    diet:        Optional[str]     = Field(default=None)
    dish_type:   Optional[str]     = Field(default=None, description="Type de plat : main|soup|dessert|…")


def _slot_recipes(info) -> list[dict]:
    """Recettes d'un créneau : {id, title_fr} (généré) ou {recipes: [...]} (édité)."""
    if not isinstance(info, dict):
        return []
    if info.get("recipes"):
        return [r for r in info["recipes"] if isinstance(r, dict)]
    return [info] if info.get("id") or info.get("title") or info.get("title_fr") else []


# ── Routes ────────────────────────────────────────────────────────────────────

def _plan_filters(
    cuisines:         Optional[str] = Query(default=None, description="Liste séparée par des virgules"),
    season:           Optional[str] = None,
    fodmap:           Optional[str] = Query(default=None, description="low | medium | high | not_high"),
    low_sugar:        bool = False, low_sodium:          bool = False,
    high_protein:     bool = False, good_source_protein: bool = False,
    low_calorie:      bool = False,
    high_fiber:       bool = False, good_source_fiber:   bool = False,
    low_ig:           bool = False, moderate_ig:         bool = False,
    high_vitamin_c:   bool = False, source_vitamin_c:    bool = False,
    high_calcium:     bool = False, high_iron:           bool = False,
    high_magnesium:   bool = False, high_potassium:      bool = False,
    high_zinc:        bool = False, antioxidant_rich:    bool = False,
    high_minerals:    bool = False,
    no_oven:          bool = False, no_blender:          bool = False,
) -> dict:
    """Filtres santé, origines et saison de /planning/mealplan, mêmes clés que
    /recettes/recherche (apply_filters). La page envoyait « health=… », clé
    inconnue, et aucune cuisine dès que plusieurs origines étaient cochées."""
    flags = {
        "low_sugar": low_sugar, "low_sodium": low_sodium,
        "high_protein": high_protein, "good_source_protein": good_source_protein,
        "low_calorie": low_calorie,
        "high_fiber": high_fiber, "good_source_fiber": good_source_fiber,
        "low_ig": low_ig, "moderate_ig": moderate_ig,
        "high_vitamin_c": high_vitamin_c, "source_vitamin_c": source_vitamin_c,
        "high_calcium": high_calcium, "high_iron": high_iron,
        "high_magnesium": high_magnesium, "high_potassium": high_potassium,
        "high_zinc": high_zinc, "antioxidant_rich": antioxidant_rich,
        "high_minerals": high_minerals,
        "no_oven": no_oven, "no_blender": no_blender,
    }
    extra: dict = {k: True for k, v in flags.items() if v}
    cuisine_list = [c.strip() for c in cuisines.split(",") if c.strip()] if cuisines else []
    if cuisine_list:
        extra["cuisines"] = cuisine_list
    if season:
        extra["season"] = season
    if fodmap:
        extra["fodmap"] = fodmap
    return extra


@router.get("/mealplan")
def mealplan(
    diet:             Optional[str] = None,
    servings:         int           = 4,
    month:            Optional[int] = None,
    batch:            bool          = False,
    meals_per_day:    int           = Query(default=2, ge=2, le=3),
    # Filtres etendus
    max_time:         Optional[int] = None,
    # Allergenes — accepte les memes flags boolean que /recettes/recherche.
    # Coherence totale avec HomePage : egg_free=true, gluten_free=true, etc.
    allergens:        Optional[str] = None,   # compat legacy : "eggs,gluten"
    gluten_free:      bool          = False,
    lactose_free:     bool          = False,
    nut_free:         bool          = False,
    egg_free:         bool          = False,
    dairy_free:       bool          = False,
    soy_free:         bool          = False,
    cuisine:          Optional[str] = None,
    dish_type:        Optional[str] = None,
    difficulty:       Optional[str] = None,
    exclude_ids:      Optional[str] = None,
    diversity:        float         = Query(default=0.5, ge=0.0, le=1.0),
    anti_waste:       bool          = Query(default=True, description="Réutiliser les ingrédients entamés dans la semaine"),
    max_portion_cost: Optional[float] = Query(default=None, gt=0, le=100, description="Budget : coût max par portion (€)"),
    extra:            dict          = Depends(_plan_filters),
    user: dict | None = Depends(get_optional_user),
):
    """Genere un plan de repas hebdomadaire personnalise."""
    from backend.core.validators import is_valid_diet
    from backend.engine.planning_engine.planner import generate_plan
    if diet and not is_valid_diet(diet):
        from backend.core.validators import ALLOWED_DIETS
        raise HTTPException(status_code=422,
            detail=f"Regime invalide : '{diet}'. Valeurs acceptees : {sorted(ALLOWED_DIETS)}")

    # Mapping legacy allergens comma-string (_free suffixes -> noms tags.allergens)
    _ALLERGEN_TAG = {
        'egg_free': 'eggs', 'gluten_free': 'gluten', 'lactose_free': 'lactose',
        'nut_free': 'tree_nuts', 'dairy_free': 'milk', 'soy_free': 'soy',
    }
    allergen_list = []
    if allergens:
        for a in allergens.split(","):
            a = a.strip().lower()
            allergen_list.append(_ALLERGEN_TAG.get(a, a))

    # fix: les IDs v6 sont des strings (ex: "dip_baba_ghanoush_dbd030")
    exclude_list = [x.strip() for x in exclude_ids.split(",") if x.strip()] if exclude_ids else []


    return generate_plan(
        diet=diet or None,
        month=month,
        batch_cooking=batch,
        max_time=max_time,
        allergen_exclude=allergen_list or None,
        # Flags boolean — meme logique que filter_service.apply_filters
        gluten_free=gluten_free,
        lactose_free=lactose_free,
        nut_free=nut_free,
        egg_free=egg_free,
        dairy_free=dairy_free,
        soy_free=soy_free,
        cuisine=cuisine or None,
        dish_type=dish_type or None,
        difficulty=difficulty or None,
        exclude_ids=exclude_list or None,
        diversity=diversity,
        anti_waste=anti_waste,
        max_portion_cost=max_portion_cost,
        filters=extra or None,
    )


@router.post("/mealplan/export_ics")
def export_ics(payload: MealPlanExportRequest, user: dict = Depends(get_user)):
    """Exporte un plan de repas au format .ics (calendrier)."""
    from datetime import date, timedelta
    plan = payload.plan
    try:
        start = date.fromisoformat(payload.start_date) if payload.start_date else date.today()
    except ValueError:
        start = date.today()

    DAYS  = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//AlimUnified//FR",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]

    # Le plan généré porte title_fr (pas title) : le titre retombait sur le
    # nom du créneau (« lunch — lunch »). Petit-déjeuner à 8 h, pas 19 h.
    HOURS = {"breakfast": "080000", "petit_dejeuner": "080000",
             "lunch": "120000", "dejeuner": "120000"}
    for i, day in enumerate(DAYS):
        for slot, info in (plan.get(day) or {}).items():
            recs = _slot_recipes(info)
            if not recs:
                continue
            title = " + ".join(r.get("title_fr") or r.get("title") or slot for r in recs)
            d = (start + timedelta(days=i)).strftime("%Y%m%d")
            h = HOURS.get(slot, "190000")
            lines += [
                "BEGIN:VEVENT",
                f"UID:{d}-{slot}@alimunified",
                f"DTSTART;VALUE=DATE-TIME:{d}T{h}",
                "DURATION:PT30M",
                f"SUMMARY:{slot} — {title}",
                "END:VEVENT",
            ]
    lines.append("END:VCALENDAR")
    return {
        "ics_content": "\r\n".join(lines),
        "filename":    f"plan_{start.isoformat()}.ics",
    }


@router.post("/shopping_list")
def shopping_list_route(payload: ShoppingListRequest, user: dict | None = Depends(get_optional_user)):
    """Génère la liste de courses depuis un plan hebdomadaire."""
    from backend.engine.planning_engine.shopping import shopping_list       # ✅ migré
    return shopping_list(payload.plan)


@router.post("/shopping_list_from_recipes")
def shopping_from_recipes_route(payload: ShoppingFromRecipesRequest, user: dict | None = Depends(get_optional_user)):
    """Genere la liste de courses depuis une selection libre de recettes."""
    from backend.engine.planning_engine.shopping import shopping_list_from_recipes
    return shopping_list_from_recipes(payload.recipe_ids, eco=payload.eco)


# ── Correction de prix catalogue ──────────────────────────────────────────────

class PriceUpdateRequest(BaseModel):
    package_label: str  = Field(..., max_length=120, description="Label du paquet affiché (ex: 'sachet 500g')")
    new_price:     float = Field(..., gt=0, le=1000, description="Nouveau prix en euros")


class PriceReviewMessage(BaseModel):
    message: str = Field(default="", max_length=1500)


# Garde-fous : la correction touche un catalogue PARTAGÉ par tous les utilisateurs.
PRICE_MAX_RATIO = 5.0          # refus au-delà de ×5 ou ÷5 par rapport au prix actuel
PRICE_EDITS_PER_HOUR = 20      # par utilisateur
PRICE_MAX_PENDING = 20         # propositions en attente de relecture, par compte


def _catalog_path():
    from pathlib import Path
    return Path(__file__).parent.parent.parent / "data/config/prices_catalog.json"


def _read_catalog() -> dict:
    import json
    try:
        return json.loads(_catalog_path().read_text(encoding="utf-8"))
    except Exception:
        logger.exception("Lecture du catalogue de prix impossible")
        raise HTTPException(status_code=500, detail="Lecture du catalogue de prix impossible")


def _target_package(raw: dict, ingredient_key: str, package_label: str) -> tuple[dict, dict, str]:
    """(entrée, paquet, libellé) visés, ou 404/422. Tolère les préfixes « N× ». Plus
    de repli silencieux sur le premier paquet : il modifiait un autre conditionnement."""
    entry = raw.get(ingredient_key)
    if not entry:
        raise HTTPException(status_code=404, detail=f"Ingrédient inconnu : {ingredient_key}")
    packages = entry.get("packages", [])
    if not packages:
        raise HTTPException(status_code=422, detail="Aucun conditionnement pour cet ingrédient")
    clean_label = package_label.split("× ", 1)[-1] if "× " in package_label else package_label
    target = next((p for p in packages if p["label"] == clean_label), None)
    if target is None:
        raise HTTPException(status_code=404, detail=f"Conditionnement inconnu : {clean_label}")
    return entry, target, clean_label


def _check_ratio(old_price: float, new_price: float) -> None:
    if old_price > 0 and not (1 / PRICE_MAX_RATIO <= new_price / old_price <= PRICE_MAX_RATIO):
        raise HTTPException(
            status_code=422,
            detail=f"Variation trop forte ({old_price} € → {new_price} €) : "
                   f"correction limitée à ×{PRICE_MAX_RATIO:g}",
        )


def apply_to_raw(raw: dict, ingredient_key: str, package_label: str, new_price: float,
                 *, check: bool = True, jour: str | None = None) -> tuple[float, str]:
    """Applique un prix au catalogue chargé (sans l'écrire) ; renvoie
    (prix remplacé, libellé). Les autres paquets suivent dans la même proportion.
    Partagé par la modération et par le rejeu après une mise à jour du serveur
    (backend/services/donnees_en_ligne.py)."""
    from datetime import date
    entry, target, clean_label = _target_package(raw, ingredient_key, package_label)
    old_price = target["price"]
    if check:
        _check_ratio(old_price, new_price)
    if old_price > 0:
        ratio = new_price / old_price
        for pkg in entry["packages"]:
            pkg["price"] = round(pkg["price"] * ratio, 2)
    target["price"] = round(new_price, 2)      # exact sur le paquet cible
    entry["last_updated"] = jour or str(date.today())   # rejeu : date de la décision
    entry["user_corrected"] = True
    return old_price, clean_label


def write_catalog(raw: dict) -> None:
    import json
    from backend.core.data_io import load_prices_catalog
    path = _catalog_path()
    try:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)                      # écriture atomique
    except Exception:
        logger.exception("Écriture du catalogue de prix impossible")
        raise HTTPException(status_code=500, detail="Écriture du catalogue de prix impossible")
    load_prices_catalog.cache_clear()          # le prochain calcul lit les nouveaux prix


def _apply_price(ingredient_key: str, package_label: str, new_price: float, by: str) -> dict:
    """Écrit le nouveau prix dans prices_catalog.json (modération uniquement)."""
    raw = _read_catalog()
    old_price, clean_label = apply_to_raw(raw, ingredient_key, package_label, new_price)
    write_catalog(raw)
    logger.info("Prix appliqué par %s : %s [%s] %s → %s €", by, ingredient_key, clean_label,
                old_price, round(new_price, 2))
    return {"ok": True, "ingredient": ingredient_key, "package_label": clean_label,
            "old_price": old_price, "new_price": round(new_price, 2)}


@router.put("/prices/{ingredient_key}")
def update_ingredient_price(
    ingredient_key: str,
    body: PriceUpdateRequest,
    request: Request,
    response: Response,
    user: dict = Depends(get_verified_user),
    db: Session = Depends(get_db),
):
    """Propose (ou, pour la modération, applique) le prix d'un paquet.

    Le catalogue est partagé par tout le monde : un membre propose, la
    modération relit puis applique (revue de sécurité 2026-11-27). Adresse
    confirmée, 20 propositions par heure, variation limitée à ×5.
    """
    import uuid
    from backend.api.routes.contributions import is_moderator
    from backend.core.rate_limiter import check_rate_limit
    from backend.db.models import PriceProposal

    email = user.get("email", "")
    check_rate_limit(request, limit=PRICE_EDITS_PER_HOUR, window_seconds=3600, email=f"price:{email}")
    if is_moderator(email, db):
        from datetime import datetime, timezone
        result = _apply_price(ingredient_key, body.package_label, body.new_price, by=email)
        # Tracé en base comme une proposition acceptée : prices_catalog.json est
        # suivi par git, la base seule survit à une mise à jour du serveur.
        db.add(PriceProposal(id=str(uuid.uuid4()), ingredient_key=ingredient_key,
                             package_label=result["package_label"], old_price=result["old_price"],
                             new_price=result["new_price"], user_email=email, status="accepted",
                             moderator_email=email, moderator_note="Saisi directement par la modération",
                             reviewed_at=datetime.now(timezone.utc)))
        db.commit()
        return result

    _, target, clean_label = _target_package(_read_catalog(), ingredient_key, body.package_label)
    _check_ratio(target["price"], body.new_price)
    pending = (db.query(PriceProposal)
                 .filter(PriceProposal.user_email == email, PriceProposal.status == "submitted").count())
    if pending >= PRICE_MAX_PENDING:
        raise HTTPException(status_code=429, detail=f"{PRICE_MAX_PENDING} prix au plus en attente de relecture : "
                                                    "patientez un peu.")
    db.add(PriceProposal(id=str(uuid.uuid4()), ingredient_key=ingredient_key, package_label=clean_label,
                         old_price=target["price"], new_price=round(body.new_price, 2), user_email=email))
    db.commit()
    response.status_code = 202
    return {"ok": True, "pending": True, "ingredient": ingredient_key, "package_label": clean_label,
            "old_price": target["price"], "new_price": round(body.new_price, 2),
            "message": "Merci : ce prix sera relu par la modération avant d'être appliqué."}


def _proposal_out(p) -> dict:
    return {"id": p.id, "ingredient_key": p.ingredient_key, "package_label": p.package_label,
            "old_price": p.old_price, "new_price": p.new_price, "user_email": p.user_email,
            "status": p.status, "moderator_note": p.moderator_note,
            "created_at": p.created_at.isoformat() if p.created_at else None,
            "reviewed_at": p.reviewed_at.isoformat() if p.reviewed_at else None}


@router.get("/prices/moderation/queue")
def price_queue(status: str = Query("submitted", pattern="^(submitted|accepted|rejected)$"),
                _mod: dict = Depends(require_moderator), db: Session = Depends(get_db)):
    """Prix proposés par les membres, par statut (modération)."""
    from sqlalchemy import func
    from backend.db.models import PriceProposal
    rows = (db.query(PriceProposal).filter(PriceProposal.status == status)
              .order_by(PriceProposal.created_at.desc()).limit(200).all())
    counts = dict(db.query(PriceProposal.status, func.count()).group_by(PriceProposal.status).all())
    return {"status": status, "counts": counts, "results": [_proposal_out(p) for p in rows]}


def _review(db, pid: str, mod: dict, status: str, note: str):
    from datetime import datetime, timezone
    from backend.db.models import PriceProposal
    p = db.query(PriceProposal).filter(PriceProposal.id == pid).first()
    if not p:
        raise HTTPException(status_code=404, detail="Proposition introuvable")
    if p.status != "submitted":
        raise HTTPException(status_code=409, detail="Cette proposition a déjà été traitée")
    p.status, p.moderator_email = status, mod.get("email")
    p.moderator_note = (note or "").strip() or None
    p.reviewed_at = datetime.now(timezone.utc)
    return p


@router.post("/prices/moderation/{pid}/accept")
def price_accept(pid: str, body: PriceReviewMessage = PriceReviewMessage(),
                 mod: dict = Depends(require_moderator), db: Session = Depends(get_db)):
    """Applique le prix proposé au catalogue."""
    p = _review(db, pid, mod, "accepted", body.message)
    result = _apply_price(p.ingredient_key, p.package_label, p.new_price, by=mod.get("email", ""))
    # Prix réellement remplacé (il a pu changer depuis la proposition) : le
    # rejeu après une mise à jour du serveur s'appuie dessus.
    p.old_price = result["old_price"]
    db.commit()
    return {**result, "proposal": _proposal_out(p)}


@router.post("/prices/moderation/{pid}/reject")
def price_reject(pid: str, body: PriceReviewMessage = PriceReviewMessage(),
                 mod: dict = Depends(require_moderator), db: Session = Depends(get_db)):
    """Refuse le prix proposé (le catalogue ne change pas)."""
    p = _review(db, pid, mod, "rejected", body.message)
    db.commit()
    return {"ok": True, "proposal": _proposal_out(p)}


def delete_user_price_proposals(db, email: str) -> None:
    """Suppression du compte : les propositions en attente partent avec lui
    (les traitées restent, sans lien avec l'adresse, par la clé étrangère)."""
    from backend.db.models import PriceProposal
    db.query(PriceProposal).filter(PriceProposal.user_email == email,
                                   PriceProposal.status == "submitted").delete(synchronize_session=False)


@router.get("/seasonal")
def seasonal(month: int = Query(..., ge=1, le=12)):
    """Ingrédients de saison pour un mois donné (1-12). **Public.**"""
    from backend.engine.rule_engine.seasonality import seasonal_ingredients # ✅ migré
    from backend.core.data_io import load_ingredients_dict
    try:
        d        = load_ingredients_dict()
        id_to_fr = {k: v.get("canonical_name_fr", k.replace("_", " ").title()) for k, v in d.items()}
    except Exception:
        logger.warning("seasonal : erreur ignorée (repli)", exc_info=True)
        id_to_fr = {}
    ids = seasonal_ingredients(month)
    return {
        "month":          month,
        "ingredients":    ids,
        "ingredients_fr": [{"id": i, "nom": id_to_fr.get(i, i)} for i in ids],
    }


class DayNutritionRequest(BaseModel):
    plan: dict = Field(..., description="Plan hebdo {lundi:{lunch:{recipes:[...]}}}")


class BatchSessionRequest(BaseModel):
    plan: dict = Field(..., description="Plan hebdo {lundi:{lunch:{skip, servings, recipes:[{id}]}}}")


@router.post("/batch_session")
def batch_session_route(payload: BatchSessionRequest, user: dict | None = Depends(get_optional_user)):
    """
    Session de batch cooking du dimanche pour la semaine planifiée : trempage
    la veille, cuissons (légumineuses, céréales), préparations maison, légumes
    à tailler, plats entiers qui se gardent ; conservation et congélation. **Public.**
    """
    from backend.engine.planning_engine.batch import batch_session
    return batch_session(payload.plan)


class WeekCostRequest(BaseModel):
    plan: dict = Field(..., description="Plan hebdo {lundi:{lunch:{skip, servings, recipes:[{id}]}}}")


@router.post("/week_cost")
def week_cost_route(payload: WeekCostRequest, user: dict | None = Depends(get_optional_user)):
    """
    Coût de la semaine planifiée : coût consommé (portions × coût par portion,
    base du budget) et coût des courses en emballages entiers. **Public.**
    """
    from backend.engine.planning_engine.budget import week_cost
    return week_cost(payload.plan)


class WeekBalanceRequest(BaseModel):
    plan: dict = Field(..., description="Plan hebdo {lundi:{lunch:{skip, recipes:[{id}]}}}")
    diet: Optional[str] = Field(default=None, description="vegan : recettes proposées 100 % végétales")


@router.post("/week_balance")
def week_balance(payload: WeekBalanceRequest, user: dict | None = Depends(get_optional_user)):
    """
    Bilan nutritionnel de la semaine planifiée : objectifs rapportés aux repas
    réellement planifiés, manques (avec conseils et recettes qui les comblent)
    et excès (sel, sucres, graisses saturées). **Public.**
    """
    from backend.services.week_balance import balance
    return balance(payload.plan, diet=payload.diet)

class WeekCarbonRequest(BaseModel):
    plan: dict = Field(..., description="Plan hebdo {lundi:{lunch:{skip, servings, recipes:[{id, variant?, edits?}]}}}")
    diet: Optional[str] = Field(default=None, description="vegan : alternatives 100 % végétales")


@router.post("/week_carbon")
def week_carbon_route(payload: WeekCarbonRequest, user: dict | None = Depends(get_optional_user)):
    """
    Empreinte carbone de la semaine planifiée (Agribalyse, au mois en cours) :
    total, moyenne par portion comparée aux plats du catalogue, repas et
    ingrédients qui pèsent le plus avec des alternatives moins émettrices,
    produits frais hors saison. Versions vegan et modifiées prises en compte. **Public.**
    """
    from backend.services.week_carbon import week_carbon
    return week_carbon(payload.plan, diet=payload.diet)


@router.post("/daily_nutrition")
def daily_nutrition(payload: DayNutritionRequest, user: dict | None = Depends(get_optional_user)):
    """
    Agrège la nutrition de toutes les recettes par jour.
    Retourne pour chaque jour les totaux nutritionnels (somme des portions).
    """
    from backend.core.data_io import load_nutrition_graph
    ng = load_nutrition_graph()

    DAYS  = ["lundi","mardi","mercredi","jeudi","vendredi","samedi","dimanche"]
    MEALS = ["breakfast","lunch","dinner"]
    KEYS  = ["calories","protein","carbs","fat","fiber","sugar","sodium",
             "calcium","iron","vitamin_c","magnesium","potassium","zinc",
             "vitamin_b12","vitamin_a","vitamin_d","folate","omega3"]

    result = {}
    for day in DAYS:
        day_data = payload.plan.get(day, {})
        totals   = {k: 0.0 for k in KEYS}
        n_recipes = 0
        for meal in MEALS:
            slot    = day_data.get(meal, {})
            recipes = slot.get("recipes", [])
            if not recipes and isinstance(slot, dict) and slot.get("id"):
                recipes = [slot]
            for r in recipes:
                rid  = str(r.get("id", ""))
                if not rid:
                    continue
                nutr = ng.get(rid, {})
                if isinstance(r, dict) and r.get("variant"):
                    # version vegan ou modifiée par le membre : sa propre nutrition
                    from backend.core.data_io import load_recipes
                    from backend.services.recipe_edits import plan_entry_nutrition
                    recipe = next((x for x in load_recipes() if str(x.get("id")) == rid), None)
                    nutr = plan_entry_nutrition(recipe, r, ng) or {}
                for k in KEYS:
                    v = nutr.get(k) or 0
                    totals[k] += float(v)
                n_recipes += 1
        if n_recipes:
            result[day] = {k: round(v, 1) for k, v in totals.items()}
        else:
            result[day] = None
    return result


@router.post("/diversity_score")
def diversity_score(payload: DiversityScoreRequest, user: dict = Depends(get_user)):
    """Calcule le score de diversité (0-100) d'un plan hebdomadaire."""
    from backend.core.data_io import load_recipes, recipe_cuisine, recipe_techniques
    from backend.services.fridge_scoring import STAPLE, tier_of_id
    rmap = {r["id"]: r for r in load_recipes()}
    # Variété mesurée par rapport au nombre de repas, 4 parts de 25 points :
    # les anciens plafonds absolus (4 cuisines, 4 techniques, 60 ingrédients)
    # étaient atteints par presque toute semaine, et une recette répétée
    # n'était pas vue. Les basiques (sel, huile, eau…) ne comptent pas.
    ids, cuisines, techs, dish_types = [], set(), set(), set()
    ing_uses: list[str] = []
    for day_data in payload.plan.values():
        if not isinstance(day_data, dict):
            continue
        for info in day_data.values():
            for item in _slot_recipes(info):
                r = rmap.get(item.get("id"), {})
                ids.append(item.get("id") or item.get("title_fr") or item.get("title"))
                c = recipe_cuisine(r)
                if c: cuisines.add(c)
                techs.update(recipe_techniques(r))
                if r.get("dish_type"): dish_types.add(r["dish_type"])
                ing_uses.extend(
                    str(i["ingredient"]) for i in r.get("composition") or []
                    if isinstance(i, dict) and i.get("ingredient")
                    and tier_of_id(str(i["ingredient"])) != STAPLE)
    n = len(ids)
    if not n:
        return {"diversity_score": 0, "n_recipes": 0, "details": {}}
    details = {
        "recettes":     25 * len(set(ids)) / n,                       # pas de répétition
        "cuisines":     25 * min(1.0, len(cuisines) / min(n, 7)),     # ~1 cuisine par jour
        "ingredients":  25 * (len(set(ing_uses)) / len(ing_uses) if ing_uses else 0.0),
        "types_de_plat": 25 * min(1.0, len(dish_types) / min(n, 3)),  # plat, soupe, salade…
    }
    return {
        "diversity_score": round(sum(details.values())),
        "details":    {k: round(v, 1) for k, v in details.items()},
        "ingredients": len(set(ing_uses)),
        "cuisines":   len(cuisines),
        "techniques": len(techs),
        "n_recipes":  n,
    }


@router.post("/mealplan/replace")
def replace_meal(payload: MealPlanReplaceRequest, user: dict | None = Depends(get_optional_user)):
    """
    Remplace un seul repas dans un plan existant sans recalculer tout le plan.
    """
    from backend.core.data_io import load_recipes, load_nutrition_graph, is_component_recipe
    from backend.services.filter_service import apply_diet_filter

    VALID_DAYS  = {"monday", "tuesday", "wednesday", "thursday",
                   "friday", "saturday", "sunday",
                   "lundi", "mardi", "mercredi", "jeudi",
                   "vendredi", "samedi", "dimanche"}
    VALID_SLOTS = {"lunch", "dinner", "breakfast", "dejeuner", "diner", "petit_dejeuner"}
    if payload.day not in VALID_DAYS:
        raise HTTPException(status_code=422, detail=f"Jour invalide : {payload.day}")
    if payload.slot not in VALID_SLOTS:
        raise HTTPException(status_code=422, detail=f"Repas invalide : {payload.slot}")

    existing_ids = set(str(x) for x in (payload.exclude_ids or []))
    for day_data in payload.plan.values():
        if not isinstance(day_data, dict):
            continue
        for slot_data in day_data.values():
            if not isinstance(slot_data, dict):
                continue
            # Structure {id, title} (ancienne) ou {recipes: [{id, ...}]} (nouvelle)
            if slot_data.get("id"):
                existing_ids.add(str(slot_data["id"]))
            for r in slot_data.get("recipes", []):
                if isinstance(r, dict) and r.get("id"):
                    existing_ids.add(str(r["id"]))

    if payload.diet:
        from backend.core.validators import is_valid_diet, ALLOWED_DIETS
        if not is_valid_diet(payload.diet):
            raise HTTPException(status_code=422,
                detail=f"Régime invalide : '{payload.diet}'. Valeurs acceptées : {sorted(ALLOWED_DIETS)}")

    import random
    # Le cache n'est plus vidé à chaque appel (relecture du fichier inutile) ;
    # les sous-recettes (base_…) ne sont pas des plats à proposer.
    recipes    = [r for r in load_recipes() if not is_component_recipe(r)]
    candidates = apply_diet_filter(recipes, payload.diet) if payload.diet else recipes
    candidates = [r for r in candidates if str(r["id"]) not in existing_ids]

    # Filtre par dish_type si fourni
    if payload.dish_type:
        typed = [r for r in candidates if r.get("dish_type") == payload.dish_type]
        if typed:
            candidates = typed

    if not candidates:
        raise HTTPException(status_code=404,
            detail="Aucune recette disponible pour ce remplacement")

    # Sélection aléatoire dans le top-60 par iconic_score pour garantir qualité + variété illimitée
    candidates.sort(key=lambda r: r.get("scoring", {}).get("iconic", {}).get("score", 0), reverse=True)
    pool    = candidates[:60]
    new_rec = random.choice(pool)
    ng      = load_nutrition_graph()
    nutr    = ng.get(str(new_rec["id"]), {})

    new_slot = {
        "id":         new_rec["id"],
        "title_fr":   new_rec.get("titles", {}).get("fr") or new_rec.get("title_fr", ""),
        "title":      new_rec.get("titles", {}).get("original") or "",
        "_dish_type": new_rec.get("dish_type", payload.dish_type or "main"),
        "calories":   nutr.get("calories"),
        "protein":    nutr.get("protein"),
        "image":      new_rec.get("image"),
        "vegan":      (new_rec.get("diet_flags") or {}).get("vegan", False),
    }
    updated_plan = dict(payload.plan)
    if payload.day not in updated_plan:
        updated_plan[payload.day] = {}
    updated_plan[payload.day][payload.slot] = new_slot

    return {"plan": updated_plan, "replaced": new_slot,
            "day": payload.day, "slot": payload.slot}

