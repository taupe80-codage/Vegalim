"""
tests/test_terms_acceptance.py — Inscription : case « 15 ans et conditions » cochée, version enregistrée.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

import backend.api.routes.auth as auth
from backend.api.main import app
from backend.core.legal import TERMS_VERSION
from tests.test_reviews import env, USERS  # noqa: F401  (fixture partagée)


def test_inscription_refusee_sans_les_conditions(monkeypatch):
    created = []
    monkeypatch.setattr(auth, "create_user", lambda *a, **kw: created.append((a, kw)))
    monkeypatch.setattr(auth, "check_rate_limit", lambda *a, **kw: None)
    c = TestClient(app)
    res = c.post("/auth/register", json={"email": "x@exemple.com", "password": "motdepasse1"})
    assert res.status_code == 422 and "conditions" in res.json()["detail"]
    assert created == []


def test_inscription_enregistre_la_version_acceptee(monkeypatch):
    created = []
    monkeypatch.setattr(auth, "create_user", lambda *a, **kw: created.append((a, kw)))
    monkeypatch.setattr(auth, "check_rate_limit", lambda *a, **kw: None)
    monkeypatch.setattr(auth, "_issue_verification", lambda *a, **kw: None)
    c = TestClient(app)
    res = c.post("/auth/register", json={"email": "x@exemple.com", "password": "motdepasse1",
                                         "age_15_ou_plus": True})
    assert res.status_code == 201, res.text
    assert created == [(("x@exemple.com", "motdepasse1"), {"terms_version": TERMS_VERSION})]


def test_compte_ancien_accepte_les_conditions_en_vigueur(env, monkeypatch):  # noqa: F811
    """Un compte créé avant la case d'acceptation doit accepter la version en vigueur."""
    c, who, Session = env
    from backend.db.models import User
    monkeypatch.setattr(auth, "check_rate_limit", lambda *a, **kw: None)
    who["email"] = USERS[0]

    me = c.get("/auth/me").json()
    assert me["terms_accepted"] is False and me["terms_version"] is None
    assert me["terms_current"] == TERMS_VERSION

    assert c.post("/auth/accept-terms", json={}).json()["terms_accepted"] is True
    me = c.get("/auth/me").json()
    assert me["terms_accepted"] is True and me["terms_version"] == TERMS_VERSION
    with Session() as db:
        assert db.get(User, USERS[0]).terms_accepted_at is not None


def test_legal_cgu_redirige_vers_les_conditions_du_site(monkeypatch):
    """Ancienne route : renvoyait « CGU non disponible » (docs/CGU.md absent)."""
    c = TestClient(app)
    monkeypatch.setenv("APP_BASE_URL", "https://recettes.exemple.fr/ui")
    res = c.get("/legal/cgu", follow_redirects=False)
    assert res.status_code == 307
    assert res.headers["location"] == "https://recettes.exemple.fr/ui/#/conditions"
    assert res.headers["x-terms-version"] == TERMS_VERSION
    monkeypatch.delenv("APP_BASE_URL")
    res = c.get("/legal/cgu", follow_redirects=False)
    assert res.headers["location"] == "http://testserver/ui/#/conditions"
