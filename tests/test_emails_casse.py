"""
tests/test_emails_casse.py — Une adresse e-mail = un seul compte, quelle que soit la casse.

Faille constatée le 2026-11-27 : l'inscription acceptait « ADMIN@exemple.fr » à
côté de « admin@exemple.fr » (deux comptes distincts) et ce second compte
obtenait les droits de modération, ADMIN_EMAILS étant comparé en minuscules.
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.main import app
from backend.core.validators import normalize_email

ROOT = Path(__file__).resolve().parents[1]
ADMIN = "admin@exemple.fr"


def test_normalize_email():
    assert normalize_email("  Alice@Exemple.FR ") == "alice@exemple.fr"
    assert normalize_email(None) == ""


@pytest.fixture
def client(monkeypatch):
    """API branchée sur une base SQLite en mémoire, limiteur désactivé."""
    import backend.api.routes.auth as auth
    from backend.core.config import settings
    from backend.db import session
    from backend.db.models import Base

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(session, "SessionLocal", sessionmaker(bind=engine, autocommit=False, autoflush=False))
    monkeypatch.setattr(session, "DB_AVAILABLE", True)
    monkeypatch.setattr(auth, "check_rate_limit", lambda *a, **k: None)
    monkeypatch.setattr(settings, "admin_emails", {ADMIN})
    return TestClient(app)


def _inscrire(c, email, mdp="Mot-De-Passe-2026"):
    return c.post("/auth/register", json={"email": email, "password": mdp, "age_15_ou_plus": True})


def _moi(c, token):
    return c.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).json()


def test_variante_de_casse_de_l_adresse_admin_refusee(client):
    assert _inscrire(client, ADMIN).status_code == 201
    r = _inscrire(client, "ADMIN@Exemple.fr", "Autre-Mot-De-Passe-2026")
    assert r.status_code == 409                       # même compte, pas un second
    assert client.post("/auth/login", json={"email": "ADMIN@Exemple.fr",
                                            "password": "Autre-Mot-De-Passe-2026"}).status_code == 401


def test_adresse_enregistree_en_minuscules_et_connexion_sans_casse(client):
    r = _inscrire(client, "  Bob@Exemple.FR ")
    assert r.status_code == 201
    assert _moi(client, r.json()["access_token"])["email"] == "bob@exemple.fr"
    r = client.post("/auth/login", json={"email": "BOB@exemple.fr", "password": "Mot-De-Passe-2026"})
    assert r.status_code == 200
    moi = _moi(client, r.json()["access_token"])
    assert moi["email"] == "bob@exemple.fr" and moi["is_moderator"] is False


def test_jeton_emis_avec_une_autre_casse_designe_le_meme_compte(client):
    from backend.core.jwt_handler import create_token
    assert _inscrire(client, "carol@exemple.fr").status_code == 201
    assert _moi(client, create_token({"email": "Carol@Exemple.FR"}))["email"] == "carol@exemple.fr"


def test_seul_le_vrai_compte_admin_est_moderateur(client):
    from backend.services.user_service import mark_email_verified
    ordinaire = _inscrire(client, "visiteur@exemple.fr").json()["access_token"]
    admin = _inscrire(client, ADMIN).json()["access_token"]
    for e in ("visiteur@exemple.fr", ADMIN):      # adresses confirmées (test_verification_adresse.py)
        mark_email_verified(e)
    assert _moi(client, ordinaire)["is_moderator"] is False
    assert _moi(client, admin)["is_moderator"] is True
    file = "/ingredient-corrections/moderation/queue"
    assert client.get(file, headers={"Authorization": f"Bearer {ordinaire}"}).status_code == 403
    assert client.get(file, headers={"Authorization": f"Bearer {admin}"}).status_code == 200


# ── Migration a8b9c0d1e2f3 : adresses déjà enregistrées ──────────────────────

def _alembic(db: Path, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db.as_posix()}"}
    return subprocess.run([sys.executable, "-m", "alembic", *args], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=120)


def _base_avant_migration(tmp_path: Path, emails: list[str]) -> Path:
    db = tmp_path / "avant.db"
    res = _alembic(db, "upgrade", "c5d6e7f8a9b1")
    assert res.returncode == 0, res.stderr[-2000:]
    con = sqlite3.connect(db)
    for e in emails:
        con.execute("INSERT INTO users (email, password_hash, plan, is_active, email_notifications,"
                    " created_at, updated_at) VALUES (?, 'h', 'free', 1, 1, '2026-01-01', '2026-01-01')", (e,))
        con.execute("INSERT INTO notifications (user_email, kind, title, created_at)"
                    " VALUES (?, 'test', 'titre', '2026-01-01')", (e,))
        con.execute("INSERT INTO password_reset_tokens (token_hash, email, expires_at, created_at)"
                    " VALUES (?, ?, '2030-01-01', '2026-01-01')", (f"h-{e}", e))
    con.commit(); con.close()
    return db


def test_migration_met_les_adresses_en_minuscules_et_garde_les_donnees(tmp_path):
    db = _base_avant_migration(tmp_path, ["Dave@Exemple.FR", "erin@exemple.fr"])
    res = _alembic(db, "upgrade", "head")
    assert res.returncode == 0, res.stderr[-2000:]
    con = sqlite3.connect(db)
    assert sorted(r[0] for r in con.execute("SELECT email FROM users")) == ["dave@exemple.fr", "erin@exemple.fr"]
    assert sorted(r[0] for r in con.execute("SELECT user_email FROM notifications")) == ["dave@exemple.fr", "erin@exemple.fr"]
    assert sorted(r[0] for r in con.execute("SELECT email FROM password_reset_tokens")) == ["dave@exemple.fr", "erin@exemple.fr"]
    con.close()
    assert _alembic(db, "check").returncode == 0


def test_migration_s_arrete_sur_deux_comptes_qui_ne_different_que_par_la_casse(tmp_path):
    db = _base_avant_migration(tmp_path, ["Fred@exemple.fr", "fred@exemple.fr"])
    res = _alembic(db, "upgrade", "head")
    assert res.returncode != 0
    assert "Fred@exemple.fr / fred@exemple.fr" in res.stderr
    con = sqlite3.connect(db)
    assert sorted(r[0] for r in con.execute("SELECT email FROM users")) == ["Fred@exemple.fr", "fred@exemple.fr"]
    con.close()
