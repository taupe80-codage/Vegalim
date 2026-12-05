"""
Routes admin : audit qualité, stats API.

MIGRATION étape 3 — imports remplacés :
  diet_flag_auto_engine.batch_update → rule_engine.diet.batch_update     ✅
  diet_flag_auto_engine.audit        → rule_engine.diet.audit             ✅

Conservés (engines actifs non encore migrés) :
  culinary_data_quality_engine       → étape 4
  auth_middleware                    → étape 4
  pipeline                           → étape 4
  search_token_generator             → étape 4
  duplicate_recipe_detector          → étape 4
"""
import logging
logger = logging.getLogger(__name__)

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from pydantic import BaseModel, Field
from typing import Optional
from backend.core.auth_deps import require_admin

router = APIRouter(prefix="/admin", tags=["Admin"])


class PipelineRunRequest(BaseModel):
    profile: str           = Field(default="default")
    limit:   Optional[int] = Field(default=None, ge=1)


class DietFlagsRebuildRequest(BaseModel):
    force: bool = Field(default=False, description="Écraser les flags manuels")


@router.get("/quality_audit")
def quality_audit(_user = Depends(require_admin)):
    """Audit qualité complet du dataset."""
    from backend.engine.culinary_data_quality_engine import run_quality_audit  # conservé
    return run_quality_audit()


@router.get("/missing_ingredients")
def missing_ingredients_report(_user = Depends(require_admin)):
    """
    Rapport des ingrédients référencés en recette mais absents du dataset.
    Triés par fréquence décroissante.
    Permet d'identifier les lacunes à combler en priorité.
    """
    from backend.db.culinary_repositories import NutritionRepository
    report = NutritionRepository().get_missing_report()
    return {
        "total_missing": len(report),
        "unresolved": [e for e in report if not e.get("resolved")],
        "resolved":   [e for e in report if e.get("resolved")],
    }


@router.get("/api_stats")
def api_stats(_user = Depends(require_admin)):
    """Statistiques d'utilisation de l'API."""
    from backend.engine.auth_middleware import get_api_stats                   # conservé
    return get_api_stats()


@router.post("/pipeline")
def pipeline_run(payload: PipelineRunRequest, _user = Depends(require_admin)):
    """Relance le pipeline de traitement complet sur le dataset."""
    from backend.engine.pipeline import run                                    # conservé
    result = run(profile=payload.profile, limit=payload.limit, skip_errors=True)
    return {"total": result["total"], "skipped": result["skipped"],
            "errors": result["errors"][:10]}


@router.post("/diet_flags/rebuild")
def diet_flags_rebuild(
    payload: DietFlagsRebuildRequest = DietFlagsRebuildRequest(),
    _user = Depends(require_admin),
):
    """
    Recalcule les diet_flags sur tout le dataset et sauvegarde.
    { "force": true } → écrase même les flags manuels.
    """
    from backend.engine.rule_engine.diet import batch_update                  # ✅ migré
    from backend.core.data_io import load_recipes, save_json
    from backend.engine.config import DATA_ROOT
    import json

    path = DATA_ROOT / "recipes" / "recipes.json"
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    recipes_list = raw.get("recipes", raw) if isinstance(raw, dict) else raw

    result = batch_update(recipes_list, force=payload.force)

    out = {**raw, "recipes": recipes_list} if isinstance(raw, dict) else recipes_list
    save_json(path, out)
    load_recipes.cache_clear()

    return {
        "status":  "ok",
        "total":   result["total"],
        "updated": result["updated"],
        "skipped": result["skipped"],
        "stats":   result["stats"],
    }


@router.get("/diet_flags/audit")
def diet_flags_audit(_user = Depends(require_admin)):
    """Retourne les recettes dont les diet_flags divergent des valeurs calculées."""
    from backend.engine.rule_engine.diet import audit                         # ✅ migré
    from backend.core.data_io import load_recipes
    recipes = list(load_recipes())
    return {
        "divergences": audit(recipes),
        "total":       len(recipes),
    }


@router.post("/search_tokens/rebuild")
def search_tokens_rebuild(_user = Depends(require_admin)):
    """Regénère les search_tokens sur toutes les recettes."""
    from backend.engine.search_token_generator import batch_generate           # conservé
    from backend.core.data_io import load_recipes, load_catalogue_recipes
    load_recipes.cache_clear()
    # recipes.json seul : les recettes de la communauté ont leur propre fichier
    # et ne doivent pas être recopiées dans le catalogue relu à la main.
    recipes = list(load_catalogue_recipes())
    stats   = batch_generate(recipes, save=True)
    load_recipes.cache_clear()
    return {"status": "ok", **stats}


@router.post("/duplicate_check")
def duplicate_check(_user = Depends(require_admin)):
    """Détecte les doublons dans le dataset."""
    from backend.engine.duplicate_recipe_detector import report               # conservé
    from backend.core.data_io import load_recipes
    load_recipes.cache_clear()
    return report(load_recipes())


@router.get("/quota")
def get_quota(_user: dict = Depends(require_admin)):
    """Quota et informations de plan pour la clé API courante."""
    from backend.engine.auth_middleware import PLANS                           # conservé
    plan      = _user.get("plan", "free")
    plan_info = PLANS.get(plan, PLANS["free"])

    used = 0
    try:
        from backend.db.session import db_session
        from backend.db.repositories import QuotaRepository
        import hashlib
        raw_key = _user.get("raw_key", "")
        if raw_key:
            key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
            with db_session() as db:          # fix: was next(get_db()) → session never closed
                used = QuotaRepository(db).get_today_count(key_hash)
    except Exception:
        logger.warning("get_quota : erreur ignorée (repli)", exc_info=True)

    limit = plan_info.get("daily_limit", 50)
    return {
        "plan":        plan,
        "description": plan_info.get("description", ""),
        "daily_limit": limit,
        "used_today":  used,
        "remaining":   max(0, limit - used),
        "reset":       "midnight UTC",
        "features":    {
            "mealplan":   plan_info.get("features", {}).get("mealplan", False),
            "import":     plan_info.get("features", {}).get("import", False),
            "simulation": plan_info.get("features", {}).get("simulation", False),
        },
        "headers": {
            "X-RateLimit-Limit": str(limit),
            "X-RateLimit-Used":  str(used),
            "X-Plan":            plan,
        },
    }


@router.post("/purge-inactive")
def purge_inactive_accounts(
    dry_run: bool = Query(True, description="Simulation par défaut : rien n'est envoyé ni supprimé"),
    _user=Depends(require_admin),
):
    """Durée de conservation : avertit les comptes sans connexion depuis 3 ans,
    supprime ceux avertis il y a plus de 30 jours (services/account_retention.py).
    Appelé chaque mois par .github/workflows/purge-comptes-inactifs.yml."""
    from backend.services.account_retention import purge_inactive
    return purge_inactive(dry_run=dry_run)


@router.get("/sauvegarde-chiffree/verifier")
def sauvegarde_chiffree_verifier(_user=Depends(require_admin)):
    """Outils et réglages nécessaires à la sauvegarde chiffrée (pg_dump, gpg,
    phrase secrète), sans rien sauvegarder. La phrase n'est jamais renvoyée."""
    from backend.services.sauvegarde_chiffree import etat
    return etat()


@router.post("/sauvegarde-chiffree")
def sauvegarde_chiffree(_user=Depends(require_admin)):
    """Base (pg_dump) et fichiers de l'API, chiffrés ICI par gpg avec la phrase
    BACKUP_PASSPHRASE du serveur, puis relus. Appelé chaque jour par
    .github/workflows/sauvegarde.yml, qui ne reçoit ainsi que du chiffré.

    Remplace GET /admin/sauvegarde-fichiers (2026-12-05) : les fichiers et la
    base passaient en clair chez GitHub, sans contrat de sous-traitance."""
    import shutil
    from backend.services.sauvegarde_chiffree import (
        SauvegardeEnCours, SauvegardeImpossible, creer,
    )
    try:
        res = creer()
    except SauvegardeEnCours:
        raise HTTPException(status_code=409, detail="Une sauvegarde est déjà en cours.")
    except SauvegardeImpossible as e:
        logger.error("sauvegarde.chiffree impossible : %s", e)
        raise HTTPException(status_code=503, detail=str(e))
    logger.info("sauvegarde.chiffree tables=%s fichiers=%s octets_base=%s absents=%s",
                res.tables, res.fichiers, res.octets_base, ",".join(res.infos["absents"]) or "-")
    return FileResponse(
        res.chemin, media_type="application/pgp-encrypted",
        filename=f"vegalim-{res.infos['cree_le'][:10]}.tar.gpg",
        headers={"X-Sauvegarde-SHA256": res.sha256, "X-Sauvegarde-Tables": str(res.tables),
                 "X-Sauvegarde-Fichiers": str(res.fichiers), "Cache-Control": "no-store"},
        background=BackgroundTask(shutil.rmtree, res.dossier, ignore_errors=True),
    )


@router.get("/cle-sante")
def cle_sante_etat(_user=Depends(require_admin)):
    """Changement de HEALTH_DATA_KEY : combien de données de santé sont sous la
    clé actuelle, sous une ancienne clé, en clair ou illisibles. Ne renvoie
    jamais ni clé ni valeur (services/cle_sante.py)."""
    from backend.db.session import DB_AVAILABLE, SessionLocal
    from backend.services.cle_sante import etat
    if not DB_AVAILABLE:
        raise HTTPException(status_code=503, detail="Base indisponible.")
    db = SessionLocal()
    try:
        return etat(db)
    finally:
        db.close()


@router.post("/cle-sante/rechiffrer")
def cle_sante_rechiffrer(_user=Depends(require_admin)):
    """Rechiffre tout de suite avec la clé actuelle (fait aussi à chaque
    démarrage de l'API). Les valeurs illisibles ne sont jamais réécrites."""
    from backend.db.session import DB_AVAILABLE, SessionLocal
    from backend.services.cle_sante import rechiffrer
    if not DB_AVAILABLE:
        raise HTTPException(status_code=503, detail="Base indisponible.")
    db = SessionLocal()
    try:
        bilan = rechiffrer(db)
    finally:
        db.close()
    if bilan.get("erreur"):
        raise HTTPException(status_code=409 if "cours" in bilan["erreur"] else 503,
                            detail=bilan["erreur"])
    logger.info("cle_sante.rechiffrement cles=%s rechiffrees=%s illisibles=%s",
                bilan["cles"], bilan["rechiffrees"], bilan["illisibles"])
    return bilan


@router.get("/contenu-public")
def contenu_public(_user=Depends(require_admin)):
    """Archive .tar.gz du contenu public publié en ligne (photos acceptées,
    recettes de membres, corrections, prix modérés et nutrition recalculée),
    pour reconstruire le site statique : .github/workflows/deploy-site.yml.
    Le manifeste (contenu.json) donne le commit du code en ligne."""
    from backend.services.donnees_en_ligne import commit_courant
    from backend.services.sauvegarde_fichiers import (
        CONTENU_PUBLIC, MANIFESTE_CONTENU, SauvegardeEnCours, creer_archive)
    try:
        archive, resume = creer_archive(chemins=CONTENU_PUBLIC, manifeste=MANIFESTE_CONTENU,
                                        infos={"commit": commit_courant()})
    except SauvegardeEnCours:
        raise HTTPException(status_code=409, detail="Une archive est déjà en cours : réessayez dans une minute.")
    logger.info("contenu.public fichiers=%s octets=%s commit=%s",
                resume["fichiers"], resume["octets"], (resume["commit"] or "-")[:12])
    return FileResponse(
        archive, media_type="application/gzip",
        filename=f"vegalim-contenu-{resume['cree_le'][:10]}.tar.gz",
        headers={"X-Contenu-Fichiers": str(resume["fichiers"]), "Cache-Control": "no-store"},
        background=BackgroundTask(archive.unlink, missing_ok=True),
    )
