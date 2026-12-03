"""
tests/test_terms_acceptance.py — Inscription : case « 15 ans et conditions » cochée, version enregistrée.
"""
from __future__ import annotations

from fastapi.testclient import TestClient

import backend.api.routes.auth as auth
from backend.api.main import app
from backend.core.legal import TERMS_VERSION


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
