"""
tests/test_contenu_en_ligne.py — Le site statique reprend ce qui est publié en ligne (2026-12-01).

L'appli et les pages pour Google sont sur Cloudflare, l'API chez alwaysdata.
Ce que les membres publient (photos, recettes) et les décisions de la
modération (corrections, prix) vivent sur l'API. Le déploiement télécharge
GET /admin/contenu-public et scripts/contenu_en_ligne.py l'installe avant de
construire le site.
"""
from __future__ import annotations

import importlib.util
import io
import json
import tarfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.services import donnees_en_ligne as dl
from backend.services import sauvegarde_fichiers as sf

ROOT = Path(__file__).resolve().parents[1]


def _module(nom):
    spec = importlib.util.spec_from_file_location(nom, ROOT / "scripts" / f"{nom}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


cel = _module("contenu_en_ligne")
PRIX = "backend/data/config/prices_catalog.json"
COMMUNAUTE = "backend/data/recipes/community_recipes.json"
PHOTO = "backend/data/user_content/recipe_photos/soupe.jpg"


def _ecrire(racine: Path, rel: str, contenu: bytes) -> None:
    p = racine / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(contenu)


@pytest.fixture
def en_ligne(tmp_path):
    """Disque du serveur : contenu public, et ce qui ne doit jamais sortir."""
    r = tmp_path / "serveur"
    _ecrire(r, PHOTO, b"\xff\xd8soupe-du-membre")
    _ecrire(r, "backend/data/user_content/photos/en-attente.jpg", b"\xff\xd8pas-encore-relue")
    _ecrire(r, COMMUNAUTE, b'{"recipes": [{"id": "x"}]}')
    _ecrire(r, "backend/data/ingredients/ingredient_corrections.json", b"[]")
    _ecrire(r, PRIX, b'{"riz": "prix modere en ligne"}')
    _ecrire(r, "backend/data/product/api_keys.json", b'{"cle": "secret"}')
    _ecrire(r, "backend/users/history/membre@exemple.fr.json", b"{}")
    return r


def _archive(racine: Path, dossier: Path, commit: str) -> Path:
    archive, _ = sf.creer_archive(racine=racine, dossier=dossier, chemins=sf.CONTENU_PUBLIC,
                                  manifeste=sf.MANIFESTE_CONTENU, infos={"commit": commit})
    return archive


def _noms(archive: Path) -> set[str]:
    with tarfile.open(archive, "r:gz") as tar:
        return {m.name for m in tar.getmembers()}


def test_archive_ne_contient_que_du_public(en_ligne, tmp_path):
    noms = _noms(_archive(en_ligne, tmp_path, "abc"))
    assert {PHOTO, COMMUNAUTE, PRIX, "backend/data/ingredients/ingredient_corrections.json"} <= noms
    assert not any("/photos/" in n or "/product/" in n or "users/history" in n for n in noms)


def test_route_reservee_a_l_administration():
    assert TestClient(app).get("/admin/contenu-public").status_code in (401, 403)


def test_route_donne_le_commit_en_ligne(en_ligne, monkeypatch):
    from backend.core.auth_deps import require_admin
    monkeypatch.setattr(sf, "ROOT", en_ligne)
    monkeypatch.setattr(dl, "commit_courant", lambda: "abc123")
    app.dependency_overrides[require_admin] = lambda: {"email": "admin@exemple.fr"}
    try:
        r = TestClient(app).get("/admin/contenu-public")
    finally:
        app.dependency_overrides.pop(require_admin, None)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    with tarfile.open(fileobj=io.BytesIO(r.content), mode="r:gz") as tar:
        manifeste = json.load(tar.extractfile(sf.MANIFESTE_CONTENU))
        assert PHOTO in tar.getnames()
    assert manifeste["commit"] == "abc123"


@pytest.fixture
def copie(tmp_path):
    """Copie du dépôt dans GitHub Actions : prix du dépôt, une vieille photo."""
    c = tmp_path / "copie"
    _ecrire(c, PRIX, b'{"riz": "prix du depot"}')
    _ecrire(c, "backend/data/user_content/recipe_photos/retiree.jpg", b"\xff\xd8retiree-en-ligne")
    return c


def test_meme_commit_tout_est_repris(en_ligne, copie, tmp_path):
    r = cel.appliquer(_archive(en_ligne, tmp_path, "abc"), "abc", racine=copie)
    assert r["meme_code"] and r["photos"] == 1 and r["recettes_membres"]
    assert (copie / PRIX).read_bytes() == b'{"riz": "prix modere en ligne"}'
    assert (copie / PHOTO).read_bytes() == b"\xff\xd8soupe-du-membre"
    assert not (copie / "backend/data/user_content/recipe_photos/retiree.jpg").exists()


def test_api_pas_encore_a_jour_le_depot_garde_ses_fichiers(en_ligne, copie, tmp_path):
    r = cel.appliquer(_archive(en_ligne, tmp_path, "ancien"), "nouveau", racine=copie)
    assert not r["meme_code"] and r["fichiers_suivis"] == []
    assert (copie / PRIX).read_bytes() == b'{"riz": "prix du depot"}'          # nouveautés du dépôt gardées
    assert (copie / PHOTO).exists() and (copie / COMMUNAUTE).exists()          # contenu des membres repris


def _archive_main(tmp_path: Path, entrees: list[tarfile.TarInfo | tuple[str, bytes]]) -> Path:
    a = tmp_path / "piegee.tar.gz"
    with tarfile.open(a, "w:gz") as tar:
        for e in entrees + [(sf.MANIFESTE_CONTENU, b'{"commit": "abc"}')]:
            if isinstance(e, tarfile.TarInfo):
                tar.addfile(e)
            else:
                info = tarfile.TarInfo(e[0])
                info.size = len(e[1])
                tar.addfile(info, io.BytesIO(e[1]))
    return a


@pytest.mark.parametrize("entree", [
    ("backend/data/product/api_keys.json", b"{}"),                        # hors de la liste publique
    ("backend/data/user_content/recipe_photos/../../../evil.py", b"x"),   # sortie du dossier
    ("/etc/evil", b"x"),
])
def test_chemin_inattendu_rien_n_est_installe(copie, tmp_path, entree):
    a = _archive_main(tmp_path, [(COMMUNAUTE, b"{}"), entree])
    with pytest.raises(ValueError, match="chemins inattendus"):
        cel.appliquer(a, "abc", racine=copie)
    assert not (copie / COMMUNAUTE).exists()
    assert (copie / "backend/data/user_content/recipe_photos/retiree.jpg").exists()


def test_lien_symbolique_refuse(copie, tmp_path):
    lien = tarfile.TarInfo("backend/data/user_content/recipe_photos/lien.jpg")
    lien.type, lien.linkname = tarfile.SYMTYPE, "/etc/passwd"
    with pytest.raises(ValueError):
        cel.appliquer(_archive_main(tmp_path, [lien]), "abc", racine=copie)


def test_photo_d_une_recette_de_membre_sur_le_site_statique(monkeypatch):
    from backend.services import seo_pages as sp
    r = {"image_url": "/contributions/photos/jeton.jpg", "titles": {"fr": "Soupe"}}
    assert sp.recipe_image(r) == "/contributions/photos/jeton.jpg"           # pages servies par l'API
    monkeypatch.setattr(sp, "ORIGINE_API", "https://vegalim.alwaysdata.net")
    assert sp.recipe_image(r) == "https://vegalim.alwaysdata.net/contributions/photos/jeton.jpg"
    assert sp.recipe_image({"image_url": "https://ailleurs.fr/a.jpg"}) == "https://ailleurs.fr/a.jpg"


def test_le_site_statique_sert_les_photos_acceptees(tmp_path, monkeypatch):
    import backend.api.routes.photo_proposals as pp
    from backend.services import seo_pages as sp
    bss = _module("build_static_site")
    photos = tmp_path / "recipe_photos"
    photos.mkdir()
    (photos / "soupe.jpg").write_bytes(b"\xff\xd8membre")
    monkeypatch.setattr(pp, "RECIPE_PHOTO_DIR", photos)
    dist = tmp_path / "dist"
    (dist / "images" / "recipes").mkdir(parents=True)
    (dist / "images" / "recipes" / "soupe.jpg").write_bytes(b"\xff\xd8depot")
    (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    res = bss.build(tmp_path / "site", "https://vegalim.alwaysdata.net",
                    "https://recettes.sciencaroma.com", dist, limit=2)
    assert res["photos_membres"] == 1
    assert (tmp_path / "site" / "images" / "recipes" / "soupe.jpg").read_bytes() == b"\xff\xd8membre"
    assert sp.ORIGINE_API == ""                       # rendu tel quel aux pages servies par l'API
