"""
donnees_en_ligne.py — Décisions de la modération rejouées au démarrage de l'API (2026-11-30).

Cinq fichiers SUIVIS par git sont réécrits par l'API en marche, quand la
modération accepte un prix ou une correction d'ingrédient (FICHIERS_REECRITS).
Sur le serveur, `git pull` refuserait toute mise à jour qui les touche, et les
remettre à l'état du dépôt effacerait ces décisions.

La base fait foi :
  - prix : table price_proposals, statut « accepted » (y compris les prix saisis
    directement par un modérateur, tracés depuis le 2026-11-30) ;
  - nutrition : table ingredient_corrections ; le recalcul des recettes
    concernées (services/nutrition_refresh.py) se refait à partir d'elle.

Mise à jour du serveur (scripts/mettre_a_jour_serveur.sh) : les fichiers sont
remis à l'état du dépôt, le code est mis à jour, puis le redémarrage de l'API
rejoue les décisions (au_demarrage). Une restauration se termine de même par un
redémarrage. Le rejeu se fait dans le processus de l'API, qui a déjà ses données
en mémoire : un second processus Python dépasserait les 256 Mo d'alwaysdata.

Prix : le rejeu part TOUJOURS de la version du dépôt (git show HEAD:…), quel que
soit l'état du fichier, donc le résultat ne dépend que du dépôt et de la base.
Règle, comme une fusion à trois voies : un prix accepté n'est rejoué que si le
paquet a encore le prix qu'il remplaçait ; si le dépôt a changé ce prix depuis,
le dépôt l'emporte (le journal le signale).

Actif en production seulement (REJEU_DECISIONS=1/0 pour forcer) : en local, on
n'écrase pas un catalogue en cours d'édition.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
CATALOGUE = "backend/data/config/prices_catalog.json"

FICHIERS_REECRITS: tuple[str, ...] = (
    CATALOGUE,
    "backend/data/recipes/recipes.json",
    "backend/data/graphs/recipe_nutrition_graph_v1.json",
    "backend/data/graphs/recipe_scoring_graph_v1.json",
    "backend/data/ingredients/derived_from_base_recipes.json",
)

_EPS = 0.005          # prix arrondis au centime


def actif() -> bool:
    v = os.getenv("REJEU_DECISIONS", "").strip()
    if v in ("0", "1"):
        return v == "1"
    from backend.core.config import settings
    return settings.is_production


def texte_du_depot(rel: str) -> str | None:
    """Le fichier tel qu'il est dans le commit courant, ou None sans git
    (image Docker : les fichiers y sont d'origine)."""
    try:
        r = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.decode("utf-8") if r.returncode == 0 else None


def commit_courant() -> str | None:
    """Commit du code en ligne (None sans git) : le déploiement du site ne
    reprend les fichiers suivis en ligne que si l'API est sur son commit."""
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.decode().strip() if r.returncode == 0 else None


def comme_au_depot(rels: tuple[str, ...]) -> bool | None:
    """True si ces fichiers sont identiques au commit courant, False sinon,
    None sans git."""
    try:
        r = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", *rels], cwd=ROOT,
                           capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return {0: True, 1: False}.get(r.returncode)


def _egal(a: float, b: float) -> bool:
    return abs(float(a) - float(b)) < _EPS


def reappliquer_prix(db, raw: dict) -> dict:
    """Rejoue sur `raw` (catalogue chargé, modifié sur place) les prix acceptés,
    dans l'ordre où ils ont été appliqués."""
    from fastapi import HTTPException
    from backend.api.routes.planning import _target_package, apply_to_raw
    from backend.db.models import PriceProposal

    rows = (db.query(PriceProposal).filter(PriceProposal.status == "accepted")
              .order_by(PriceProposal.reviewed_at, PriceProposal.created_at).all())
    stats = {"acceptes": len(rows), "rejoues": 0, "deja_au_prix": 0, "ignores": []}
    for p in rows:
        try:
            _, cible, _ = _target_package(raw, p.ingredient_key, p.package_label)
        except HTTPException:
            stats["ignores"].append({"ingredient": p.ingredient_key, "paquet": p.package_label,
                                     "raison": "paquet absent du dépôt"})
            continue
        actuel = cible["price"]
        if _egal(actuel, p.new_price):
            stats["deja_au_prix"] += 1
        elif _egal(actuel, p.old_price):
            jour = p.reviewed_at.date().isoformat() if p.reviewed_at else None
            apply_to_raw(raw, p.ingredient_key, p.package_label, p.new_price, check=False, jour=jour)
            stats["rejoues"] += 1
        else:
            stats["ignores"].append({"ingredient": p.ingredient_key, "paquet": p.package_label,
                                     "raison": f"prix changé dans le dépôt depuis ({p.old_price} → {actuel} €), "
                                               f"{p.new_price} € non rejoué"})
    return stats


def _ecrire(chemin: Path, texte: str) -> None:
    tmp = chemin.with_suffix(".tmp")
    tmp.write_text(texte, encoding="utf-8", newline="\n")
    tmp.replace(chemin)


def rejouer_prix(db) -> dict:
    """Catalogue = version du dépôt + prix acceptés. N'écrit que si le résultat
    diffère du fichier actuel."""
    from backend.api.routes.planning import _catalog_path
    from backend.core.data_io import load_prices_catalog

    chemin = _catalog_path()
    actuel = chemin.read_text(encoding="utf-8")
    depot = texte_du_depot(CATALOGUE)
    raw = json.loads(depot if depot is not None else actuel)
    stats = reappliquer_prix(db, raw)
    stats["base"] = "dépôt" if depot is not None else "fichier"
    if stats["rejoues"]:
        cible = json.dumps(raw, ensure_ascii=False, indent=2)
    else:
        cible = depot if depot is not None else actuel
    stats["ecrit"] = cible != actuel
    if stats["ecrit"]:
        _ecrire(chemin, cible)
        load_prices_catalog.cache_clear()
    return stats


def reappliquer(db) -> dict:
    """Prix, puis corrections d'ingrédients et recalcul nutritionnel.

    Le recalcul (≈ 40 Mo de plus, le temps de le faire) n'est lancé que si les
    fichiers de nutrition sont encore ceux du dépôt, c'est-à-dire juste après
    une mise à jour : ailleurs, la modération les a déjà recalculés en marche."""
    from backend.api.routes.ingredient_corrections import rebuild_file
    from backend.db.models import IngredientCorrection
    from backend.services import nutrition_refresh

    prix = rejouer_prix(db)
    rebuild_file(db)          # fichier des corrections (non suivi), depuis la base
    ids = sorted({i for (i,) in db.query(IngredientCorrection.ingredient_id)
                                  .filter(IngredientCorrection.status == "accepted",
                                          IngredientCorrection.field != "other").distinct()})
    recalcul, etat = None, "sans objet"
    if ids:
        if comme_au_depot(FICHIERS_REECRITS[1:]) is False:
            etat = "déjà fait"
        else:
            recalcul, etat = nutrition_refresh.refresh_for_ingredients(ids), "fait"
    return {"prix": prix, "ingredients_corriges": len(ids), "recalcul": recalcul, "etat_recalcul": etat}


def au_demarrage() -> dict | None:
    """Appelé par le démarrage de l'API (backend/api/main.py). Ne lève jamais :
    une erreur ici ne doit pas empêcher l'API de démarrer."""
    if not actif():
        return None
    try:
        from backend.db.session import db_session, is_db_available
        if not is_db_available():
            logger.warning("donnees_en_ligne : base indisponible, décisions de la modération non rejouées")
            return None
        with db_session() as db:
            res = reappliquer(db)
    except Exception:
        logger.exception("donnees_en_ligne : rejeu des décisions de la modération impossible")
        return None
    p, r = res["prix"], res["recalcul"]
    logger.info("donnees_en_ligne.reappliquer base=%s prix_rejoues=%s/%s deja=%s ignores=%s ecrit=%s "
                "ingredients=%s recalcul=%s recettes_changees=%s",
                p["base"], p["rejoues"], p["acceptes"], p["deja_au_prix"], len(p["ignores"]), p["ecrit"],
                res["ingredients_corriges"], res["etat_recalcul"], r["nutrition_updated"] if r else 0)
    for i in p["ignores"]:
        logger.warning("donnees_en_ligne : prix non rejoué %s [%s] : %s", i["ingredient"], i["paquet"], i["raison"])
    return res
