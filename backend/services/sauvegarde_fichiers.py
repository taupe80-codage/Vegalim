"""
sauvegarde_fichiers.py — Archive des fichiers que l'API écrit en marche (2026-11-30).

Tout ne vit pas dans PostgreSQL : l'API écrit aussi sur son disque. Une
sauvegarde de la base seule (pg_dump) perdrait les photos des membres.
L'offre gratuite d'alwaysdata ne garde que 3 jours de
sauvegardes : chaque jour, .github/workflows/sauvegarde.yml appelle
POST /admin/sauvegarde-chiffree, qui joint cette archive à un pg_dump et chiffre
le tout sur le serveur (sauvegarde_chiffree.py) : rien ne sort en clair.

Restauration : depuis la racine du dépôt sur le serveur,
    tar -xzf fichiers.tar.gz
(les chemins de l'archive sont relatifs à cette racine), puis redémarrer l'API.

Les fichiers SUIVIS par git que l'API réécrit (prix, nutrition recalculée :
donnees_en_ligne.FICHIERS_REECRITS) ne sont PAS dans l'archive : la base garde
ces décisions et l'API les rejoue au démarrage. Les restaurer depuis une
archive écraserait les nouveautés du dépôt arrivées depuis.
"""
from __future__ import annotations

import io
import json
import os
import tarfile
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

from backend.services.donnees_en_ligne import FICHIERS_REECRITS

ROOT = Path(__file__).resolve().parents[2]

# Chemins relatifs à la racine du dépôt. Un dossier est pris en entier.
CHEMINS: tuple[str, ...] = (
    "backend/data/user_content",                        # photos des membres et photos de recettes acceptées
    "backend/data/recipes/community_recipes.json",      # recettes de la communauté publiées
    "backend/data/ingredients/ingredient_corrections.json",  # corrections d'ingrédients acceptées
    "backend/data/product",                             # clés d'API de secours (la base fait foi), quotas, statistiques
    "backend/users/history",                            # historique d'apprentissage des membres
)

MANIFESTE = "sauvegarde.json"

# Contenu PUBLIC publié en ligne, repris par le déploiement du site statique
# (GET /admin/contenu-public, scripts/contenu_en_ligne.py) : photos acceptées,
# recettes publiées, corrections acceptées, et les fichiers suivis dans leur
# état en ligne (prix modérés, nutrition recalculée). Rien de personnel : ni
# historiques, ni clés, ni photos en attente de relecture (user_content/photos).
DOSSIER_PHOTOS_PUBLIEES = "backend/data/user_content/recipe_photos"
CONTENU_PUBLIC: tuple[str, ...] = (
    DOSSIER_PHOTOS_PUBLIEES,
    "backend/data/recipes/community_recipes.json",
    "backend/data/ingredients/ingredient_corrections.json",
    *FICHIERS_REECRITS,
)
MANIFESTE_CONTENU = "contenu.json"

_EN_COURS = threading.Lock()


class SauvegardeEnCours(RuntimeError):
    """Une archive est déjà en cours de fabrication (une seule à la fois)."""


def _fichiers(chemin: Path):
    if chemin.is_file():
        yield chemin
        return
    for f in sorted(chemin.rglob("*")):
        # Fichiers cachés : .gitignore et fichiers temporaires des écritures
        # atomiques (.community_*.json, *.tmp) en cours de remplacement.
        if f.is_file() and not f.name.startswith(".") and f.suffix != ".tmp":
            yield f


def _ajouter(tar: tarfile.TarFile, f: Path, racine: Path) -> int | None:
    """Ajoute un fichier ; renvoie sa taille, ou None s'il a disparu entre-temps.

    Le fichier est ouvert AVANT de lire sa taille : s'il est remplacé pendant
    l'archivage (écriture atomique), on garde la version ouverte, entière."""
    try:
        fh = open(f, "rb")
    except FileNotFoundError:
        return None
    with fh:
        info = tar.gettarinfo(arcname=f.relative_to(racine).as_posix(), fileobj=fh)
        info.uid = info.gid = 0
        info.uname = info.gname = ""
        tar.addfile(info, fh)
        return info.size


def creer_archive(racine: Path | None = None, dossier: Path | None = None,
                  chemins: tuple[str, ...] = CHEMINS, manifeste: str = MANIFESTE,
                  infos: dict | None = None) -> tuple[Path, dict]:
    """Écrit l'archive .tar.gz dans un fichier temporaire (à supprimer par
    l'appelant) et renvoie (chemin, résumé). Lit les fichiers par morceaux :
    la mémoire ne dépend pas de la taille des photos. `infos` s'ajoute au
    résumé écrit dans le manifeste."""
    racine = racine or ROOT
    if not _EN_COURS.acquire(blocking=False):
        raise SauvegardeEnCours()
    try:
        fd, tmp = tempfile.mkstemp(prefix="vegalim-fichiers-", suffix=".tar.gz",
                                   dir=str(dossier) if dossier else None)
        os.close(fd)
        archive = Path(tmp)
        resume = {"cree_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "fichiers": 0, "octets": 0, "absents": [], **(infos or {})}
        try:
            with tarfile.open(archive, "w:gz", compresslevel=6) as tar:
                for rel in chemins:
                    chemin = racine / rel
                    if not chemin.exists():
                        resume["absents"].append(rel)
                        continue
                    for f in _fichiers(chemin):
                        taille = _ajouter(tar, f, racine)
                        if taille is not None:
                            resume["fichiers"] += 1
                            resume["octets"] += taille
                # Manifeste en dernier : il décrit ce que l'archive contient.
                brut = json.dumps(resume, ensure_ascii=False, indent=1).encode("utf-8")
                info = tarfile.TarInfo(manifeste)
                info.size = len(brut)
                info.mtime = int(datetime.now(timezone.utc).timestamp())
                tar.addfile(info, io.BytesIO(brut))
        except BaseException:
            archive.unlink(missing_ok=True)
            raise
        return archive, resume
    finally:
        _EN_COURS.release()
