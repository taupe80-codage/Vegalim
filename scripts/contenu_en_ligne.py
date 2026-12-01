"""
contenu_en_ligne.py — Reprend le contenu publié en ligne avant de construire le site statique (2026-12-01).

Le site statique (Cloudflare) est construit par GitHub à partir du dépôt ; ce
que les membres publient vit sur l'API (alwaysdata). Le déploiement
(.github/workflows/deploy-site.yml) télécharge GET /admin/contenu-public et ce
script l'installe dans la copie du dépôt, aux mêmes chemins que sur le serveur,
avant scripts/build_static_site.py :

- photos acceptées, recettes de membres, corrections acceptées : toujours ;
- fichiers suivis par git dans leur état en ligne (prix modérés, nutrition
  recalculée : donnees_en_ligne.FICHIERS_REECRITS) : seulement si l'API tourne
  sur le commit déployé. Sinon (code poussé, serveur pas encore mis à jour),
  les prendre effacerait les nouveautés du dépôt ; les pages gardent les
  données du dépôt jusqu'au déploiement suivant (chaque nuit).

Seuls les chemins de sauvegarde_fichiers.CONTENU_PUBLIC sont acceptés, en
fichiers ordinaires (filtre « data » de tarfile : ni lien, ni chemin qui sorte
du dépôt).

Usage : python scripts/contenu_en_ligne.py contenu.tar.gz --commit <sha>
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.services.donnees_en_ligne import FICHIERS_REECRITS  # noqa: E402
from backend.services.sauvegarde_fichiers import (  # noqa: E402
    CONTENU_PUBLIC, DOSSIER_PHOTOS_PUBLIEES, MANIFESTE_CONTENU)


def _dans(nom: str, chemins) -> bool:
    return ".." not in nom.split("/") and any(nom == c or nom.startswith(c + "/") for c in chemins)


def appliquer(archive: Path, commit: str, racine: Path = ROOT) -> dict:
    with tarfile.open(archive, "r:gz") as tar:
        manifeste = json.load(tar.extractfile(MANIFESTE_CONTENU))
        meme_code = bool(commit) and manifeste.get("commit") == commit
        voulus = [c for c in CONTENU_PUBLIC if meme_code or c not in FICHIERS_REECRITS]
        membres, refuses = [], []
        for m in tar.getmembers():
            if m.name == MANIFESTE_CONTENU:
                continue
            (membres if m.isfile() and _dans(m.name, voulus) else refuses).append(m)
        # Chemin hors de la liste publique : l'API et ce script ne sont pas
        # d'accord sur ce qui est public. Rien n'est installé, le déploiement
        # s'arrête plutôt que de publier.
        inattendus = [m.name for m in refuses if m.name not in FICHIERS_REECRITS]
        if inattendus:
            raise ValueError(f"archive refusée, chemins inattendus : {', '.join(inattendus[:10])}")
        # Une photo retirée en ligne ne doit pas survivre dans la copie.
        shutil.rmtree(racine / DOSSIER_PHOTOS_PUBLIEES, ignore_errors=True)
        tar.extractall(racine, members=membres, filter="data")
    noms = [m.name for m in membres]
    return {
        "commit_api": manifeste.get("commit"),
        "meme_code": meme_code,
        "fichiers": len(noms),
        "photos": sum(1 for n in noms if n.startswith(DOSSIER_PHOTOS_PUBLIEES + "/")),
        "recettes_membres": "backend/data/recipes/community_recipes.json" in noms,
        "fichiers_suivis": [n for n in noms if n in FICHIERS_REECRITS],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("archive", type=Path)
    ap.add_argument("--commit", required=True, help="commit déployé (github.sha)")
    a = ap.parse_args()
    try:
        r = appliquer(a.archive, a.commit.strip())
    except ValueError as e:
        raise SystemExit(f"Contenu en ligne : {e}")
    print(f"Contenu en ligne : {r['fichiers']} fichier(s), dont {r['photos']} photo(s) de membres ; "
          f"recettes de membres : {'oui' if r['recettes_membres'] else 'aucune'}")
    api = (r["commit_api"] or "inconnu")[:12]
    if r["meme_code"]:
        print(f"API sur le commit déployé ({api}) : prix modérés et nutrition recalculée repris.")
    else:
        msg = (f"API sur le commit {api}, site sur {a.commit[:12]} : prix et nutrition pris dans le dépôt. "
               "Mettre le serveur à jour et redémarrer l'API ; le déploiement de la nuit reprendra tout.")
        print(f"::notice::{msg}" if os.getenv("GITHUB_ACTIONS") else msg)


if __name__ == "__main__":
    main()
