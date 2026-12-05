"""
routes/recipes.py — Recettes : recherche, fiche, top, variante vegan.

Routes publiques (sans auth) :
  GET  /recettes              — liste paginée avec filtres
  GET  /recettes/top          — classement global
  GET  /recettes/top/{id}     — fiche recette complète  
  POST /recettes/recherche    — recherche textuelle + filtres

Routes authentifiées (plan free+) :
  POST /recettes/{id}/variante  — variante vegan à la demande
  POST /recommend               — pipeline recommandation personnalisé
  POST /recettes/{id}/feedback  — enregistre une interaction

Routes graphe → routes/graph.py (séparées pour SRP)

Enrichissement nutritionnel → services/enrichment_service.py
"""
import logging
logger = logging.getLogger(__name__)

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from typing import Optional

from backend.core.auth_deps        import get_user, get_optional_user, get_premium_user
from backend.core.rate_limiter     import check_rate_limit
from backend.services.reco_service import recommend
from backend.services.filter_service import apply_diet_filter, apply_filters
from backend.services.enrichment_service import enrich_one, enrich_why
from backend.core.data_io          import (
    load_recipes, load_nutrition_graph, load_score_graph,
    load_ingredients_dict, load_availability_graph, recipe_cuisine,
    is_component_recipe,
)

# Engines utilisés directement dans ce fichier (variante vegan + similaires)
from backend.engine.rule_engine.variants      import vegan_variant
from backend.engine.search_engine.similar     import find_similar_by_id
from backend.services.scoring_service         import score_recipe as _score_recipe

router = APIRouter(prefix="/recettes", tags=["Recettes"])


# Alias locaux pour les call sites existants dans ce fichier
_enrich_why         = enrich_why
_compute_enrichment = enrich_one

# ── Modèles Pydantic ──────────────────────────────────────────────────────────

class SearchRequest(BaseModel):
    query:       str           = Field(default="", max_length=200)
    filtre:      Optional[str] = Field(default=None, description="vegan | vegetarien | …")
    cuisine:     Optional[str] = Field(default=None)
    cuisines:    list[str]     = Field(default_factory=list, description="Filtre multi-cuisines (OR)")
    technique:   Optional[str] = Field(default=None)
    max_time:    Optional[int] = Field(default=None, ge=1, le=480)
    difficulty:  Optional[str] = Field(default=None, description="easy | medium | hard")
    season:      Optional[str] = Field(default=None, description="spring | summer | autumn | winter")
    # ── Allergènes & régime ───────────────────────────────────────────────────
    gluten_free:    bool          = Field(default=False)
    lactose_free:   bool          = Field(default=False)
    nut_free:       bool          = Field(default=False)
    egg_free:       bool          = Field(default=False)
    dairy_free:     bool          = Field(default=False)
    soy_free:       bool          = Field(default=False)
    # ── Type de plat (multi — filtre OR) ─────────────────────────────────────
    dish_type:       Optional[str] = Field(default=None)
    dish_types:      list[str]     = Field(default_factory=list)
    # ── Limit ─────────────────────────────────────────────────────────────────
    limit:       int           = Field(default=20, ge=1, le=500)
    # ── Macros & énergie ──────────────────────────────────────────────────────
    high_protein:         bool         = Field(default=False)
    good_source_protein:  bool         = Field(default=False)
    low_calorie:          bool         = Field(default=False)
    high_fiber:           bool         = Field(default=False)
    good_source_fiber:    bool         = Field(default=False)
    low_ig:               bool         = Field(default=False)
    moderate_ig:          bool         = Field(default=False)
    fodmap:               Optional[str] = Field(default=None, description="low | medium | high")
    max_kcal:             Optional[int] = Field(default=None)
    low_sugar:            bool         = Field(default=False)
    low_sodium:           bool         = Field(default=False)
    # ── Micronutriments (filtrés via diet_flags_enriched post-enrich) ─────────
    high_vitamin_c:       bool         = Field(default=False)
    source_vitamin_c:     bool         = Field(default=False)
    high_vitamin_d:       bool         = Field(default=False)
    source_vitamin_d:     bool         = Field(default=False)
    high_folate:          bool         = Field(default=False)
    source_folate:        bool         = Field(default=False)
    high_calcium:         bool         = Field(default=False)
    high_iron:            bool         = Field(default=False)
    good_source_iron:     bool         = Field(default=False)
    high_magnesium:       bool         = Field(default=False)
    source_magnesium:     bool         = Field(default=False)
    high_potassium:       bool         = Field(default=False)
    good_source_potassium: bool        = Field(default=False)
    high_zinc:            bool         = Field(default=False)
    source_zinc:          bool         = Field(default=False)
    high_minerals:        bool         = Field(default=False, description="Riche en au moins un minéral")
    no_oven:              bool         = Field(default=False, description="Sans four")
    no_blender:           bool         = Field(default=False, description="Sans mixeur")
    high_omega3:          bool         = Field(default=False)
    source_omega3:        bool         = Field(default=False)
    antioxidant_rich:     bool         = Field(default=False)
    # ── Holistiques ───────────────────────────────────────────────────────────
    astro_element: Optional[str] = Field(default=None)
    moon_phase:  Optional[str] = Field(default=None)
    cycle_phase: Optional[str] = Field(default=None)


class UnifiedScoreRequest(BaseModel):
    recipe:       dict         = Field(..., description="Recette à scorer")
    profile:      str          = Field(default="default")
    profile_data: dict         = Field(default_factory=dict)


# _apply_filters -> filter_service.apply_filters (alias pour call sites existants)
_apply_filters = apply_filters


# ── Routes publiques ──────────────────────────────────────────────────────────

@router.get("")
@router.get("/")
def list_recettes(
    request: Request,
    skip:         int           = Query(default=0,   ge=0),
    limit:        int           = Query(default=20,  ge=1, le=600),
    diet:         Optional[str] = Query(default=None, description="vegan | vegetarien"),
    cuisine:      Optional[str] = Query(default=None, description="Cuisine ou pays (anglais)"),
    technique:    Optional[str] = Query(default=None),
    max_time:     Optional[int] = Query(default=None, ge=1),
    # ── Flags diététiques ─────────────────────────────────────────────────────
    gluten_free:  bool          = Query(default=False),
    lactose_free: bool          = Query(default=False),
    nut_free:     bool          = Query(default=False),
    # ── Health scores ─────────────────────────────────────────────────────────
    fodmap:       Optional[str] = Query(default=None, description="low | medium | high"),
    high_protein: bool          = Query(default=False, description=">20g protéines/portion"),
    low_calorie:  bool          = Query(default=False, description="<300 kcal/portion"),
    high_fiber:   bool          = Query(default=False, description=">8g fibres/portion"),
    low_ig:       bool          = Query(default=False, description="IG bas"),
    max_kcal:     Optional[int] = Query(default=None, ge=1, description="kcal max par portion"),
    astro_element: Optional[str] = Query(default=None, description="Air | Terre | Eau | Feu"),
    moon_phase:   Optional[str] = Query(default=None, description="nouvelle_lune | etc."),
    cycle_phase:  Optional[str] = Query(default=None, description="menstrual | follicular | ovulatory | luteal"),
    menopause:    bool          = Query(default=False, description="Calcium, protéines, magnésium, soja/lin, oméga-3 : ≥ 2 critères"),
    include_components: bool    = Query(default=False, description="Inclure les sous-recettes"),
    no_oven:      bool          = Query(default=False, description="Sans four"),
    no_blender:   bool          = Query(default=False, description="Sans mixeur"),
    sort:         str           = Query(default="iconic_score"),
):
    """Liste paginée des recettes avec filtres combinables. **Public.**"""
    check_rate_limit(request, limit=120, window_seconds=60)
    # Sous-recettes exclues par défaut : elles restent trouvables par la
    # recherche texte, le type « Préparations de base » et la fiche recette.
    recipes = [r for r in load_recipes() if include_components or not is_component_recipe(r)]
    if sort == "title_fr":
        recipes.sort(key=lambda r: r.get("titles", {}).get("fr", ""))
    else:
        recipes.sort(key=lambda r: r.get("scoring", {}).get("iconic", {}).get("score", 0), reverse=True)
    if menopause:
        # Recettes qui remplissent le plus de critères d'abord (tri stable :
        # ordre précédent conservé à score égal) ; sous-recettes exclues
        from backend.services.filter_service import menopause_score, MENOPAUSE_MIN_SCORE
        scored = [(menopause_score(r), r) for r in recipes if not is_component_recipe(r)]
        scored = [(s, r) for s, r in scored if s >= MENOPAUSE_MIN_SCORE]
        scored.sort(key=lambda x: -x[0])
        recipes = [r for _, r in scored]

    filtered, total = _apply_filters(
        recipes, diet, cuisine, technique, max_time,
        gluten_free, skip, limit,
        lactose_free=lactose_free,
        nut_free=nut_free,
        fodmap=fodmap,
        high_protein=high_protein,
        low_calorie=low_calorie,
        high_fiber=high_fiber,
        low_ig=low_ig,
        max_kcal=max_kcal,
        astro_element=astro_element,
        moon_phase=moon_phase,
        cycle_phase=cycle_phase,
        no_oven=no_oven,
        no_blender=no_blender,
    )
    return {
        "total":   total,
        "skip":    skip,
        "limit":   limit,
        "filters": {
            "diet": diet, "cuisine": cuisine, "technique": technique,
            "max_time": max_time,
            "gluten_free": gluten_free, "lactose_free": lactose_free, "nut_free": nut_free,
            "fodmap": fodmap, "high_protein": high_protein,
            "low_calorie": low_calorie, "high_fiber": high_fiber, "low_ig": low_ig, "max_kcal": max_kcal,
        },
        "results": _enrich_why(filtered, filters={"diet": diet, "high_protein": high_protein, "low_calorie": low_calorie, "high_fiber": high_fiber, "low_ig": low_ig, "cycle_phase": cycle_phase}),
    }


class CycleRecipesRequest(BaseModel):
    phase:     Optional[str] = Field(default=None, pattern="^(menstrual|follicular|ovulatory|luteal)$")
    menopause: bool          = Field(default=False)
    limit:     int           = Field(default=500, ge=1, le=600)
    include_components: bool = Field(default=False)


@router.post("/cycle")
def recettes_cycle(req: CycleRecipesRequest, request: Request,
                   _user: dict = Depends(get_premium_user)):
    """Recettes pour une phase du cycle ou la ménopause. **Premium.**

    Même résultat que GET /recettes?cycle_phase=… / ?menopause=true, mais la
    donnée de santé voyage dans le corps de la requête : elle n'apparaît ni dans
    le journal d'accès de l'hébergeur ni dans les métriques, qui ne gardent que
    l'adresse (RGPD art. 5-1-c et 9, docs/rgpd/registre.md). Rien n'est enregistré."""
    check_rate_limit(request, limit=120, window_seconds=60)
    recipes = [r for r in load_recipes() if req.include_components or not is_component_recipe(r)]
    recipes.sort(key=lambda r: r.get("scoring", {}).get("iconic", {}).get("score", 0), reverse=True)
    if req.menopause:
        from backend.services.filter_service import menopause_score, MENOPAUSE_MIN_SCORE
        scored = [(menopause_score(r), r) for r in recipes if not is_component_recipe(r)]
        scored = [(s, r) for s, r in scored if s >= MENOPAUSE_MIN_SCORE]
        scored.sort(key=lambda x: -x[0])
        recipes = [r for _, r in scored]
    filtered, total = _apply_filters(recipes, None, None, None, None, False, 0, req.limit,
                                     cycle_phase=req.phase)
    return {"total": total, "skip": 0, "limit": req.limit,
            "results": _enrich_why(filtered, filters={"cycle_phase": req.phase})}


_TOP_TTL_S = 600
_top_cache: dict = {"src": None, "at": 0.0, "results": None}


def _top_ranking() -> list[dict]:
    """Tout le catalogue classé pour un visiteur anonyme, gardé 10 minutes et
    recalculé dès que le catalogue est rechargé (recette publiée, mise à jour).
    Le calcul complet prend ~0,5 s en local et ~2 s chez alwaysdata (audit du
    site en ligne, 2026-12-05) alors que le résultat ne dépend pas de l'appel."""
    import time
    recipes = load_recipes()
    now = time.monotonic()
    c = _top_cache
    # Comparer l'objet lui-même (gardé en référence) et non son id(), qui peut
    # être réattribué à une autre liste une fois l'ancienne libérée.
    if c["results"] is None or c["src"] is not recipes or now - c["at"] > _TOP_TTL_S:
        c["results"] = recommend("", email=None, limit=len(recipes))
        c["src"], c["at"] = recipes, now
    return c["results"]


@router.get("/top")
def top_recettes(
    request: Request,
    skip:  int           = Query(default=0,  ge=0),
    limit: int           = Query(default=20, ge=1, le=100),
    diet:  Optional[str] = Query(default=None),
):
    """Top recettes par score global. **Public.**"""
    check_rate_limit(request, limit=60, window_seconds=60)
    # Tout le catalogue classé : avec limit×2, total était faux et
    # skip ≥ limit×2 renvoyait une liste vide.
    results = _top_ranking()
    if diet:
        results = apply_diet_filter(results, diet)
    return {"total": len(results), "skip": skip, "limit": limit,
            "results": results[skip: skip + limit]}


@router.get("/de-saison")
def de_saison(
    request: Request,
    limit: int           = Query(default=6, ge=0, le=50),
    month: Optional[int] = Query(default=None, ge=1, le=12, description="mois (défaut : mois en cours)"),
    diet:  Optional[str] = Query(default=None, description="vegan | vegetarien : limite `results` et `total`"),
):
    """Plats de saison du mois : `ids` de tous les plats « de_saison » (badge des
    cartes, quelle que soit la page qui les affiche) et les `limit` premiers par
    score iconique (rubrique de l'accueil). `diet` ne restreint que la rubrique
    (`results`, `total`) : les `ids` du badge restent ceux de tout le catalogue.
    **Public.**"""
    check_rate_limit(request, limit=60, window_seconds=60)
    import datetime
    from backend.services.enrichment_service import seasonal_tag
    month = month or datetime.date.today().month
    plats = [r for r in load_recipes() if not is_component_recipe(r)]
    in_season = [r for r in plats if seasonal_tag(r, month)[0] == "de_saison"]
    in_season.sort(key=lambda r: r.get("scoring", {}).get("iconic", {}).get("score", 0), reverse=True)
    shown = apply_diet_filter(in_season, diet) if diet else in_season
    return {
        "month":   month,
        "total":   len(shown),
        "ids":     [r["id"] for r in in_season],
        "results": _enrich_why(shown[:limit]) if limit else [],
    }


@router.get("/decouverte")
def decouverte(request: Request, user: dict | None = Depends(get_optional_user)):
    """
    Mode Découverte — 3 recettes selon des logiques différentes :
    recette du jour (saisonnière), cuisine à explorer, surprise nutritionnelle.
    **Public — personnalisé si connecté.**
    """
    check_rate_limit(request, limit=30, window_seconds=60)
    import datetime, hashlib
    from backend.engine.rule_engine.seasonality import season_ratio

    recipes   = [r for r in load_recipes() if not is_component_recipe(r)]
    sg        = load_score_graph()
    ng        = load_nutrition_graph()
    email     = (user or {}).get("email")
    today     = datetime.date.today()
    month     = today.month

    # ── 1. Recette du jour ────────────────────────────────────────────────────
    def season_score(r):
        ratio = season_ratio(r, month) or 0.0
        base  = sg.get(str(r["id"]), {}).get("overall_score", 5.0)
        return ratio * 4 + base * 0.6

    # Tirée du jour parmi les 20 mieux classées (de saison + bien notées) :
    # l'index seed % N piochait dans tout le catalogue trié.
    seed            = int(hashlib.md5(str(today).encode()).hexdigest(), 16)
    top_seasonal    = sorted(recipes, key=season_score, reverse=True)[:20]
    recette_du_jour = top_seasonal[seed % len(top_seasonal)]

    # ── 2. Cuisine à explorer ─────────────────────────────────────────────────
    seen_cuisines = set()
    if email:
        try:
            from backend.engine.reco_engine.learning import load_history
            history    = load_history(email)
            viewed_ids = history.get("viewed", set())
            for r in recipes:
                if r["id"] in viewed_ids:
                    c = recipe_cuisine(r)
                    if c:
                        seen_cuisines.add(c)
        except Exception:
            logger.warning("decouverte : erreur ignorée (repli)", exc_info=True)

    cuisine_candidates = [
        r for r in recipes
        if recipe_cuisine(r) not in seen_cuisines
        and r["id"] != recette_du_jour["id"]
    ] or [r for r in recipes if r["id"] != recette_du_jour["id"]]

    cuisine_a_explorer = max(cuisine_candidates,
                             key=lambda r: sg.get(str(r["id"]), {}).get("overall_score", 0))

    # ── 3. Surprise nutritionnelle ────────────────────────────────────────────
    MICRO_FOCUS  = [("iron", "riche_en_fer"), ("calcium", "riche_en_calcium"),
                   ("vitamin_c", "riche_en_vitamine_c"), ("fiber", "riche_en_fibres")]
    # Le nutriment change chaque jour et la recette est tirée parmi les 10
    # plus riches : la boucle s'arrêtait au fer, toujours sur la même recette.
    used_ids     = {recette_du_jour["id"], cuisine_a_explorer["id"]}
    key, best_label = MICRO_FOCUS[seed % len(MICRO_FOCUS)]
    rich = sorted(
        (r for r in recipes
         if r["id"] not in used_ids and (ng.get(str(r["id"]), {}).get(key) or 0) > 0),
        key=lambda r: ng.get(str(r["id"]), {}).get(key) or 0, reverse=True,
    )[:10]
    best_surprise = rich[(seed // len(MICRO_FOCUS)) % len(rich)] if rich else None
    if not best_surprise:
        best_surprise = next((r for r in recipes if r["id"] not in used_ids), recipes[0])
        best_label = "populaire"

    return {
        "date":  str(today),
        "month": month,
        "recette_du_jour": {
            "id": recette_du_jour.get("id"),
            "title_fr": recette_du_jour.get("titles", {}).get("fr"),
            "iconic_score": recette_du_jour.get("scoring", {}).get("iconic", {}).get("score"),
            "diet_flags": recette_du_jour.get("tags", {}).get("diet", []),
            "raison": "de_saison_et_bien_notée",
        },
        "cuisine_a_explorer": {
            "id": cuisine_a_explorer.get("id"),
            "title_fr": cuisine_a_explorer.get("titles", {}).get("fr"),
            "iconic_score": cuisine_a_explorer.get("scoring", {}).get("iconic", {}).get("score"),
            "cuisine": recipe_cuisine(cuisine_a_explorer),
            "raison":  "cuisine_non_explorée",
        },
        "surprise_nutritionnelle": {
            "id": best_surprise.get("id"),
            "title_fr": best_surprise.get("titles", {}).get("fr"),
            "iconic_score": best_surprise.get("scoring", {}).get("iconic", {}).get("score"),
            "raison": best_label,
        },
    }


@router.get("/search")
def search_get(
    request:     Request,
    q:           str           = Query(default="", max_length=200),
    diet:        Optional[str] = Query(default=None),
    cuisine:     Optional[str] = Query(default=None),
    max_time:    Optional[int] = Query(default=None, ge=1, le=480),
    gluten_free: bool          = Query(default=False),
    limit:       int           = Query(default=10, ge=1, le=50),
):
    """Recherche GET — public, SEO-friendly."""
    check_rate_limit(request, limit=60, window_seconds=60)
    # recommend() vient de reco_service (importé en tête de fichier)  ✅
    result   = recommend(query=q, email=None, diet_override=diet, limit=limit * 2)
    filtered, total = _apply_filters(result, None, cuisine, None, max_time, gluten_free, 0, limit)
    return {
        "query": q, "total": total, "limit": limit,
        "filters": {"diet": diet, "cuisine": cuisine, "max_time": max_time},
        "results": filtered,
    }


@router.get("/{recipe_id}")
def get_recette(recipe_id: str, request: Request):
    """Fiche recette complète. **Public.**"""
    check_rate_limit(request, limit=120, window_seconds=60)
    recipes = load_recipes()
    recipe  = next((r for r in recipes if str(r.get("id","")) == str(recipe_id)), None)
    if not recipe:
        raise HTTPException(status_code=404, detail=f"Recette {recipe_id} introuvable")
    result = dict(recipe)
    result.update(_compute_enrichment(recipe))
    # Ingrédients riches en glucides non adaptés au diabète (affichés sur la
    # fiche pour l'objectif « Glycémie / diabète »)
    try:
        from backend.engine.diabetes import diabetes_watch
        result["diabetes_watch"] = diabetes_watch(recipe)
    except Exception as e:  # la fiche reste servie sans l'information
        logger.warning("diabetes_watch (fiche) échoué : %s", e)
    # Matériel nécessaire, déduit des étapes (le champ equipment manque souvent)
    from backend.engine.equipment import recipe_equipment
    result["equipment_needed"] = recipe_equipment(recipe)
    # La fiche sait d'avance si une version vegan fiable existe : sinon, pas de bouton
    if not (recipe.get("diet_flags") or {}).get("vegan"):
        try:
            v = vegan_variant(recipe)
            result["vegan_variant"] = {"available": v["source"] == "generated", "reason": v.get("reason")}
        except Exception as e:  # la fiche reste servie sans l'information
            logger.warning("vegan_variant (fiche) échoué : %s", e)
    return result


@router.post("/recherche")
def recherche(
    req:     SearchRequest,
    request: Request,
    user:    dict | None = Depends(get_optional_user),
    skip:    int  = Query(default=0, ge=0),
    # limit est maintenant dans le body (req.limit) — le Query param reste
    # pour compatibilité ascendante avec les clients qui l'envoient en URL
    limit_qs: int = Query(default=0, ge=0, le=100, alias="limit"),
):
    """Recherche textuelle avec filtres. **Public — personnalisée si connecté.**"""
    check_rate_limit(request, limit=60, window_seconds=60)
    # Priorité : body > query string > défaut
    limit  = req.limit if limit_qs == 0 else limit_qs
    email  = user["email"] if user else None

    # FIX dish_type / structural filters :
    # Quand la requête texte est vide, recommend() écrête le pool à limit*3
    # recettes scorées AVANT apply_filters(). Le scoring favorisant les plats
    # principaux, les desserts/snacks/entrées n'entrent jamais dans le pool →
    # dish_types=['dessert'] retourne toujours 0 résultats.
    #
    # Solution : requête vide → charger les 845 recettes directement (même
    # comportement que GET /recettes) et trier par score iconique.
    # Requête non-vide → recommend() reste pertinent pour la recherche textuelle,
    # mais on multiplie le pool par 10 pour couvrir toutes les catégories.
    has_text_query = bool(req.query and req.query.strip())
    if not has_text_query:
        # Pas de texte : filtres structurels seuls → tout le catalogue trié par
        # score, sans les sous-recettes sauf si le type de plat les demande
        # (« Préparations de base », sauce…). Avec du texte, elles restent.
        from backend.core.data_io import wants_components
        keep = wants_components(list(req.dish_types or []) + [req.dish_type or ""])
        results = [r for r in load_recipes() if keep or not is_component_recipe(r)]
        results.sort(
            key=lambda r: r.get("scoring", {}).get("iconic", {}).get("score", 0),
            reverse=True,
        )
        # Appliquer le filtre régime du profil (diet_override) si présent
        if req.filtre:
            from backend.services.filter_service import apply_diet_filter
            results = apply_diet_filter(results, req.filtre)
    else:
        # Requête texte : recommend() pour pertinence, pool agrandi pour ne pas
        # écrêter les catégories de niche (desserts, snacks, breakfasts…).
        # 1000 > taille max du catalogue (845) — garantit que toutes les recettes
        # correspondant à la requête sont incluses avant le filtre dish_type.
        results = recommend(req.query, email=email, diet_override=req.filtre, limit=1000)

    # FIX #8 : une seule passe _apply_filters (total + pagination) — élimine le
    # double calcul identique qui doublait le temps de filtrage sous charge.
    all_filtered, total = _apply_filters(
        results, None, req.cuisine, req.technique, req.max_time,
        req.gluten_free, 0, len(results),
        lactose_free=req.lactose_free,   nut_free=req.nut_free,
        egg_free=req.egg_free,           dairy_free=req.dairy_free,
        soy_free=req.soy_free,
        dish_type=req.dish_type,         dish_types=req.dish_types,
        cuisines=req.cuisines,
        difficulty=req.difficulty,       season=req.season,
        low_sugar=req.low_sugar,         low_sodium=req.low_sodium,
        high_protein=req.high_protein,   good_source_protein=req.good_source_protein,
        low_calorie=req.low_calorie,
        high_fiber=req.high_fiber,       good_source_fiber=req.good_source_fiber,
        low_ig=req.low_ig,               moderate_ig=req.moderate_ig,
        fodmap=req.fodmap,
        max_kcal=req.max_kcal,
        high_vitamin_c=req.high_vitamin_c,   source_vitamin_c=req.source_vitamin_c,
        high_vitamin_d=req.high_vitamin_d,   source_vitamin_d=req.source_vitamin_d,
        high_folate=req.high_folate,         source_folate=req.source_folate,
        high_calcium=req.high_calcium,
        high_iron=req.high_iron,             good_source_iron=req.good_source_iron,
        high_magnesium=req.high_magnesium,   source_magnesium=req.source_magnesium,
        high_potassium=req.high_potassium,   good_source_potassium=req.good_source_potassium,
        high_zinc=req.high_zinc,             source_zinc=req.source_zinc,
        high_minerals=req.high_minerals,
        no_oven=req.no_oven,                 no_blender=req.no_blender,
        high_omega3=req.high_omega3,         source_omega3=req.source_omega3,
        antioxidant_rich=req.antioxidant_rich,
        astro_element=req.astro_element, moon_phase=req.moon_phase,
        cycle_phase=req.cycle_phase,
    )
    filtered = all_filtered[skip: skip + limit]
    
    filtered_enriched = _enrich_why(filtered, filters={"diet": req.filtre, "high_protein": req.high_protein, "low_calorie": req.low_calorie, "high_fiber": req.high_fiber, "low_ig": req.low_ig, "cycle_phase": req.cycle_phase})
    return {"query": req.query, "total": total, "skip": skip, "limit": limit,
            "results": filtered_enriched}


class RecommendRequest(BaseModel):
    query: str           = Field(default="")
    diet:  Optional[str] = Field(default=None)
    limit: int           = Field(default=20, ge=1, le=50)


@router.post("/recommend")
def recommend_pipeline(
    payload: RecommendRequest,
    request: Request,
    user:    dict         = Depends(get_premium_user),
    # Query params conservés pour rétro-compat (anciens clients CLI / B2B)
    q_query: str           = Query(default="",   alias="query"),
    q_diet:  Optional[str] = Query(default=None, alias="diet"),
    q_limit: int           = Query(default=0,    alias="limit", ge=0, le=50),
):
    """Pipeline de recommandation complet personnalisé.

    Accepte les paramètres depuis le **body JSON** (usage normal frontend)
    ou depuis la **query string** (rétro-compat B2B / curl).
    Priorité : query string > body > défaut.
    """
    check_rate_limit(request, limit=30, window_seconds=60)
    # Résolution : query string prime sur body si explicitement fournis
    effective_query = q_query or payload.query
    effective_diet  = q_diet  or payload.diet
    effective_limit = q_limit if q_limit > 0 else payload.limit

    email   = user["email"] if user else None
    results = recommend(effective_query, email=email, diet_override=effective_diet, limit=effective_limit)
    return {
        "query":  effective_query,
        "user":   user["email"],
        "total":  len(results),
        "results": results,
    }


@router.post("/{recipe_id}/variante")
def vegan_variant_route(recipe_id: str, user: dict = Depends(get_premium_user)):
    """Génère une variante vegan à la demande."""
    recipes = load_recipes()
    recipe  = next((r for r in recipes if str(r.get("id","")) == str(recipe_id)), None)
    if not recipe:
        raise HTTPException(status_code=404, detail=f"Recette {recipe_id} introuvable")
    if recipe.get("diet_flags", {}).get("vegan"):
        # Même forme que vegan_variant() (la page lit « substitutions »)
        return {"recipe": recipe, "substitutions": [], "unresolved": [], "source": "already_vegan"}
    try:
        result = vegan_variant(recipe)
    except Exception as e:
        logger.warning("vegan_variant échoué : %s", e)
        raise HTTPException(status_code=503,
            detail="Le moteur de variantes est temporairement indisponible.")
    if not result:
        raise HTTPException(status_code=422, detail="Impossible de générer une variante vegan")
    if result["source"] == "unavailable":       # pas de version vegan fiable : rien à enrichir
        return result
    # Même enrichissement que la fiche : nutrition, prix, carbone, badges « sans X »
    # recalculés sur la composition de la variante (pas ceux de l'original)
    variant = result["recipe"]
    enriched = _compute_enrichment(variant)
    enriched.pop("diet_flags_enriched", None)   # celui de la variante (allergènes recalculés)
    variant.update(enriched)
    return result


@router.post("/score/unified")
def score_unified(payload: UnifiedScoreRequest, user: dict = Depends(get_premium_user)):
    """Score une recette externe selon les 7 dimensions CDC_03c."""
    return _score_recipe(payload.recipe, profile=payload.profile,
                         profile_data=payload.profile_data)


class FeedbackRequest(BaseModel):
    action:       str            = Field(default="like",
                                        description="like | dislike | cook | skip | plan")
    score_shown:  Optional[float] = Field(default=None, ge=0, le=10)
    profile_used: Optional[str]   = None


@router.post("/{recipe_id}/feedback", status_code=204)
def recipe_feedback(recipe_id: str, payload: FeedbackRequest,
                    user: dict = Depends(get_user)):
    """Enregistre une interaction — alimente le learning_engine."""
    VALID = {"view", "like", "dislike", "plan", "cook", "skip"}
    if payload.action not in VALID:
        raise HTTPException(status_code=422,
            detail=f"Action invalide. Valeurs : {sorted(VALID)}")
    # Comme /profil/interaction : un ID inconnu était enregistré en base.
    if not any(str(r.get("id", "")) == recipe_id for r in load_recipes()):
        raise HTTPException(status_code=404, detail=f"Recette {recipe_id} introuvable")
    from backend.services.interaction_service import save_interaction
    save_interaction(
        email=user["email"], recipe_id=recipe_id,
        action=payload.action, score_shown=payload.score_shown,
        profile_used=payload.profile_used,
    )


@router.get("/{recipe_id}/similaires")
def similar_recipes(recipe_id: str, request: Request,
                    limit: int = Query(default=5, ge=1, le=20),
                    diet: Optional[str] = Query(None)):
    """Recettes similaires. **Public.** diet : seulement ce régime (version vegan affichée)."""
    check_rate_limit(request, limit=60, window_seconds=60)
    similar = find_similar_by_id(recipe_id, limit=limit, diet=diet)
    if not similar and not any(r["id"] == recipe_id for r in load_recipes()):
        raise HTTPException(status_code=404, detail=f"Recette {recipe_id} introuvable")
    return {"recipe_id": recipe_id, "count": len(similar), "similar": similar}

