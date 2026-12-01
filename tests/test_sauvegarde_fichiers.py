"""
tests/test_sauvegarde_fichiers.py — Archive des fichiers écrits en marche par l'API (2026-11-30).

La sauvegarde quotidienne (.github/workflows/sauvegarde.yml) prend la base par
pg_dump et le reste par GET /admin/sauvegarde-fichiers.
"""
from __future__ import annotations

import io
import json
import tarfile
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.services import sauvegarde_fichiers as sf

ROOT = Path(__file__).resolve().parents[1]


def _ecrire(racine: Path, rel: str, contenu: bytes) -> None:
    p = racine / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(contenu)


@pytest.fixture
def faux_disque(tmp_path):
    racine = tmp_path / "depot"
    _ecrire(racine, "backend/data/user_content/photos/abc.jpg", b"\xff\xd8photo")
    _ecrire(racine, "backend/data/user_content/recipe_photos/soupe.jpg", b"\xff\xd8soupe")
    _ecrire(racine, "backend/data/config/prices_catalog.json", b'{"riz": 2.1}')        # suivi par git : exclu
    _ecrire(racine, "backend/data/recipes/community_recipes.json", b'{"recipes": []}')
    _ecrire(racine, "backend/data/product/api_keys.json", b'{"k": "hash"}')
    _ecrire(racine, "backend/data/product/.gitignore", b"*.json\n")              # exclu
    _ecrire(racine, "backend/data/recipes/.community_x1.json", b"{")             # écriture en cours : exclu
    _ecrire(racine, "backend/data/user_content/photos/abc.jpg.tmp", b"partiel")  # exclu
    return racine


def _lire(archive: Path | bytes) -> dict[str, bytes]:
    tar = (tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") if isinstance(archive, bytes)
           else tarfile.open(archive, "r:gz"))
    with tar:
        return {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}


def test_archive_reprend_les_fichiers_et_les_chemins(faux_disque, tmp_path):
    archive, resume = sf.creer_archive(racine=faux_disque, dossier=tmp_path)
    try:
        contenu = _lire(archive)
    finally:
        archive.unlink()
    assert contenu["backend/data/user_content/photos/abc.jpg"] == b"\xff\xd8photo"
    assert contenu["backend/data/user_content/recipe_photos/soupe.jpg"] == b"\xff\xd8soupe"
    assert contenu["backend/data/recipes/community_recipes.json"] == b'{"recipes": []}'
    assert "backend/data/config/prices_catalog.json" not in contenu       # rejoué depuis la base
    assert contenu["backend/data/product/api_keys.json"] == b'{"k": "hash"}'
    assert not any(Path(n).name.startswith(".") or n.endswith(".tmp") for n in contenu)
    assert resume["fichiers"] == 4
    assert "backend/users/history" in resume["absents"]
    manifeste = json.loads(contenu[sf.MANIFESTE])
    assert manifeste["fichiers"] == 4 and manifeste["absents"] == resume["absents"]


def test_restauration_a_l_identique(faux_disque, tmp_path):
    archive, _ = sf.creer_archive(racine=faux_disque, dossier=tmp_path)
    cible = tmp_path / "restaure"
    with tarfile.open(archive, "r:gz") as tar:
        tar.extractall(cible, filter="data")
    archive.unlink()
    for rel in ("backend/data/user_content/photos/abc.jpg", "backend/data/recipes/community_recipes.json"):
        assert (cible / rel).read_bytes() == (faux_disque / rel).read_bytes()


def test_une_seule_archive_a_la_fois(faux_disque, tmp_path):
    assert sf._EN_COURS.acquire(blocking=False)
    try:
        with pytest.raises(sf.SauvegardeEnCours):
            sf.creer_archive(racine=faux_disque, dossier=tmp_path)
    finally:
        sf._EN_COURS.release()
    assert list(tmp_path.glob("vegalim-fichiers-*")) == []


def test_fichier_disparu_pendant_l_archivage(tmp_path):
    with tarfile.open(tmp_path / "a.tar.gz", "w:gz") as tar:
        assert sf._ajouter(tar, tmp_path / "absent.jpg", tmp_path) is None


def test_tous_les_chemins_ecrits_par_l_api_sont_sauvegardes():
    """Garde-fou : un chemin d'écriture déplacé sans mettre à jour CHEMINS
    sortirait silencieusement de la sauvegarde. Seuls les fichiers suivis par
    git que l'API réécrit en sont exclus : la base garde ces décisions et l'API
    les rejoue au démarrage (services/donnees_en_ligne.py)."""
    from backend.api.routes.photo_proposals import RECIPE_PHOTO_DIR
    from backend.api.routes.planning import _catalog_path
    from backend.engine.reco_engine.learning import _HISTORY_DIR
    from backend.engine import derived_registry
    from backend.services import api_key_service, nutrition_refresh
    from backend.services.donnees_en_ligne import FICHIERS_REECRITS
    from backend.services.contribution_service import COMMUNITY_PATH, PHOTO_DIR
    from backend.services.ingredient_sheet import CORRECTIONS_PATH
    ecrits = [PHOTO_DIR, RECIPE_PHOTO_DIR, COMMUNITY_PATH, CORRECTIONS_PATH, _catalog_path(),
              nutrition_refresh.RECIPES_PATH,
              nutrition_refresh.GRAPH_DIR / "recipe_nutrition_graph_v1.json",
              nutrition_refresh.GRAPH_DIR / "recipe_scoring_graph_v1.json",
              api_key_service._KEYS_FILE, api_key_service._USERS_FILE, _HISTORY_DIR / "x.json",
              derived_registry.REGISTRY]
    couverts = [(ROOT / c).resolve() for c in sf.CHEMINS]
    rejoues = {(ROOT / f).resolve() for f in FICHIERS_REECRITS}
    for p in ecrits:
        p = Path(p).resolve()
        assert p in rejoues or any(p == c or c in p.parents for c in couverts), f"non sauvegardé : {p}"
    assert not any(r == c or c in r.parents for r in rejoues for c in couverts)


def test_route_reservee_a_l_administration():
    assert TestClient(app).get("/admin/sauvegarde-fichiers").status_code in (401, 403)


def test_route_renvoie_l_archive_et_supprime_le_fichier_temporaire(faux_disque, tmp_path, monkeypatch):
    from backend.core.auth_deps import require_admin
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(sf, "ROOT", faux_disque)
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    app.dependency_overrides[require_admin] = lambda: {"email": "admin@exemple.fr"}
    try:
        r = TestClient(app).get("/admin/sauvegarde-fichiers")
    finally:
        app.dependency_overrides.pop(require_admin, None)
    assert r.status_code == 200
    assert r.headers["x-sauvegarde-fichiers"] == "4"
    assert r.headers["cache-control"] == "no-store"
    assert "backend/data/user_content/photos/abc.jpg" in _lire(r.content)
    assert list(temp.iterdir()) == []          # supprimé une fois envoyé


def test_route_occupee(faux_disque, monkeypatch):
    from backend.core.auth_deps import require_admin
    monkeypatch.setattr(sf, "ROOT", faux_disque)
    app.dependency_overrides[require_admin] = lambda: {"email": "admin@exemple.fr"}
    assert sf._EN_COURS.acquire(blocking=False)
    try:
        assert TestClient(app).get("/admin/sauvegarde-fichiers").status_code == 409
    finally:
        sf._EN_COURS.release()
        app.dependency_overrides.pop(require_admin, None)
