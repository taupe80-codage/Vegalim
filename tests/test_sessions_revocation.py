"""
tests/test_sessions_revocation.py — Un mot de passe changé coupe les sessions ouvertes.

Avant le 2026-11-27, un jeton volé restait valable 24 h après la réinitialisation
du mot de passe, et /auth/refresh le prolongeait sans fin.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.main import app

EMAIL, MDP = "lea@exemple.fr", "Mot-De-Passe-2026"


@pytest.fixture
def c(monkeypatch):
    import backend.api.routes.auth as auth
    from backend.db import session
    from backend.db.models import Base
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(session, "SessionLocal", sessionmaker(bind=engine, autocommit=False, autoflush=False))
    monkeypatch.setattr(session, "DB_AVAILABLE", True)
    monkeypatch.setattr(auth, "check_rate_limit", lambda *a, **k: None)
    client = TestClient(app)
    assert client.post("/auth/register", json={"email": EMAIL, "password": MDP, "age_15_ou_plus": True}).status_code == 201
    return client


def _moi(c, tok):
    return c.get("/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code


def _connexion(c, mdp=MDP):
    return c.post("/auth/login", json={"email": EMAIL, "password": mdp}).json()["access_token"]


def test_reinitialisation_du_mot_de_passe_coupe_les_jetons_ouverts(c):
    import backend.api.routes.auth as auth
    ancien = _connexion(c)
    assert _moi(c, ancien) == 200
    auth._store_reset_token("jeton-reinit-test-0001", EMAIL)
    assert c.post("/auth/reset-password", json={"token": "jeton-reinit-test-0001",
                                                "new_password": "Nouveau-Mot-De-Passe-2026"}).status_code == 200
    assert _moi(c, ancien) == 401
    assert c.post("/auth/refresh", headers={"Authorization": f"Bearer {ancien}"}).status_code == 401
    assert _moi(c, _connexion(c, "Nouveau-Mot-De-Passe-2026")) == 200


def test_se_deconnecter_partout(c):
    a, b = _connexion(c), _connexion(c)
    assert c.post("/auth/logout-all", headers={"Authorization": f"Bearer {a}"}).status_code == 204
    assert _moi(c, a) == 401 and _moi(c, b) == 401
    assert _moi(c, _connexion(c)) == 200


def test_jeton_renouvele_garde_la_version(c):
    tok = _connexion(c)
    neuf = c.post("/auth/refresh", headers={"Authorization": f"Bearer {tok}"}).json()["access_token"]
    assert _moi(c, neuf) == 200


def test_jeton_sans_version_accepte_tant_que_rien_n_a_change(c):
    from backend.core.jwt_handler import create_token
    assert _moi(c, create_token({"email": EMAIL})) == 200           # jetons émis avant ce changement
    assert _moi(c, create_token({"email": EMAIL, "sv": "pas-un-nombre"})) == 401
