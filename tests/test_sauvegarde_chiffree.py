"""
tests/test_sauvegarde_chiffree.py — Sauvegarde chiffrée sur le serveur (2026-12-05).

La base et les fichiers ne doivent plus sortir en clair vers GitHub : l'API fait
le pg_dump, l'archive des fichiers et le chiffrement gpg, puis relit le résultat.
pg_dump est remplacé ici par un faux dump ; gpg est le vrai (test sauté sans gpg).
"""
from __future__ import annotations

import gzip
import io
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.services import sauvegarde_chiffree as sc
from backend.services import sauvegarde_fichiers as sf

PHRASE = "phrase-de-test-assez-longue-1234"
GPG = shutil.which("gpg")
avec_gpg = pytest.mark.skipif(GPG is None, reason="gpg absent")


def _faux_dump(tables=("public.users", "public.alembic_version", "public.recipe_reviews")):
    def dump(dest: Path) -> None:
        lignes = "".join(f"CREATE TABLE {t} (\n    id integer\n);\n" for t in tables)
        with gzip.open(dest, "wt", encoding="utf-8") as f:
            f.write("-- PostgreSQL database dump\n" + lignes)
    return dump


@pytest.fixture
def serveur(tmp_path, monkeypatch):
    racine = tmp_path / "depot"
    photo = racine / "backend/data/user_content/photos/abc.jpg"
    photo.parent.mkdir(parents=True)
    photo.write_bytes(b"\xff\xd8photo")
    monkeypatch.setattr(sf, "ROOT", racine)
    monkeypatch.setattr(sc, "dump_base", _faux_dump())
    monkeypatch.setenv(sc.PHRASE_ENV, PHRASE)
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    return temp


def _dechiffrer(donnees: bytes, tmp_path: Path) -> dict[str, bytes]:
    chiffre, phrase = tmp_path / "s.tar.gpg", tmp_path / "phrase"
    chiffre.write_bytes(donnees)
    phrase.write_text(PHRASE, encoding="utf-8")
    out = subprocess.run([GPG, "--batch", "--quiet", "--pinentry-mode", "loopback",
                          "--passphrase-file", str(phrase), "--decrypt", str(chiffre)],
                         capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(out), mode="r") as tar:
        return {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}


@pytest.fixture
def admin():
    from backend.core.auth_deps import require_admin
    app.dependency_overrides[require_admin] = lambda: {"email": "admin@exemple.fr"}
    yield TestClient(app)
    app.dependency_overrides.pop(require_admin, None)


@avec_gpg
def test_sauvegarde_chiffree_se_relit_et_ne_laisse_rien_en_clair(serveur, tmp_path):
    res = sc.creer()
    try:
        assert sorted(p.name for p in res.dossier.iterdir()) == ["sauvegarde.tar.gpg"]
        donnees = res.chemin.read_bytes()
        assert b"CREATE TABLE" not in donnees and b"photo" not in donnees
        contenu = _dechiffrer(donnees, tmp_path)
    finally:
        shutil.rmtree(res.dossier)
    assert sorted(contenu) == ["base.sql.gz", "fichiers.tar.gz"]
    assert b"CREATE TABLE public.users" in gzip.decompress(contenu["base.sql.gz"])
    with tarfile.open(fileobj=io.BytesIO(contenu["fichiers.tar.gz"]), mode="r:gz") as tar:
        assert "backend/data/user_content/photos/abc.jpg" in tar.getnames()
    assert res.tables == 3 and res.fichiers == 1


def test_sans_phrase_secrete_rien_n_est_fait(serveur, monkeypatch):
    monkeypatch.delenv(sc.PHRASE_ENV)
    with pytest.raises(sc.SauvegardeImpossible, match="BACKUP_PASSPHRASE"):
        sc.creer()
    assert list(serveur.iterdir()) == []


@avec_gpg
def test_dump_incomplet_refuse_et_efface(serveur, monkeypatch):
    monkeypatch.setattr(sc, "dump_base", _faux_dump(tables=("public.recipe_reviews",)))
    with pytest.raises(sc.SauvegardeImpossible, match="public.users"):
        sc.creer()
    assert list(serveur.iterdir()) == []


def test_mot_de_passe_hors_de_la_ligne_de_commande():
    env = sc._env_pg("postgresql://alim:secret@postgresql-x.alwaysdata.net:5432/base")
    assert env["PGPASSWORD"] == "secret" and env["PGUSER"] == "alim"
    assert env["PGHOST"] == "postgresql-x.alwaysdata.net" and env["PGDATABASE"] == "base"


def test_verifier_ne_renvoie_pas_la_phrase(admin, monkeypatch):
    monkeypatch.setenv(sc.PHRASE_ENV, PHRASE)
    r = admin.get("/admin/sauvegarde-chiffree/verifier")
    assert r.status_code == 200
    assert r.json()["phrase_configuree"] is True
    assert PHRASE not in r.text


def test_routes_reservees_a_l_administration():
    c = TestClient(app)
    assert c.post("/admin/sauvegarde-chiffree").status_code in (401, 403)
    assert c.get("/admin/sauvegarde-chiffree/verifier").status_code in (401, 403)
    assert c.get("/admin/sauvegarde-fichiers").status_code in (404, 405)   # l'ancienne route en clair a disparu


@avec_gpg
def test_route_envoie_le_chiffre_et_nettoie(serveur, admin, tmp_path):
    import hashlib
    r = admin.post("/admin/sauvegarde-chiffree")
    assert r.status_code == 200, r.text
    assert r.headers["x-sauvegarde-sha256"] == hashlib.sha256(r.content).hexdigest()
    assert r.headers["cache-control"] == "no-store"
    assert sorted(_dechiffrer(r.content, tmp_path)) == ["base.sql.gz", "fichiers.tar.gz"]
    assert list(serveur.iterdir()) == []          # dossier temporaire supprimé après envoi


def test_route_sans_phrase_repond_503(serveur, admin, monkeypatch):
    monkeypatch.delenv(sc.PHRASE_ENV)
    r = admin.post("/admin/sauvegarde-chiffree")
    assert r.status_code == 503 and "BACKUP_PASSPHRASE" in r.json()["detail"]


def test_route_occupee(serveur, admin):
    assert sc._EN_COURS.acquire(blocking=False)
    try:
        assert admin.post("/admin/sauvegarde-chiffree").status_code == 409
    finally:
        sc._EN_COURS.release()
