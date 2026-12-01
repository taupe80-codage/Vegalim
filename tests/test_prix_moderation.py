"""
tests/test_prix_moderation.py — Les prix proposés par les membres passent par la modération.

Avant le 2026-11-27, n'importe quel compte réécrivait le catalogue de prix partagé
(×5 à chaque correction, sans relecture).
"""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.main import app
from backend.engine.config import DATA_ROOT

MEMBRE, MOD = "membre@exemple.fr", "mod@exemple.fr"


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    import backend.api.routes.planning as planning
    from backend.core import rate_limiter
    from backend.core.auth_deps import get_user
    from backend.core.config import settings
    from backend.db.models import Base, User
    from backend.db.session import get_db
    from backend.db import session

    catalogue = tmp_path / "prices_catalog.json"
    shutil.copy(DATA_ROOT / "config" / "prices_catalog.json", catalogue)
    monkeypatch.setattr(planning, "_catalog_path", lambda: catalogue)
    monkeypatch.setattr(rate_limiter, "check_rate_limit", lambda *a, **k: None)
    monkeypatch.setattr(settings, "admin_emails", {MOD})

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        for e in (MEMBRE, MOD):
            db.add(User(email=e, password_hash="x", email_verified_at=datetime(2026, 1, 1, tzinfo=timezone.utc)))
        db.commit()
    monkeypatch.setattr(session, "SessionLocal", Session)

    def _db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    who = {"email": MEMBRE}
    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_user] = lambda: dict(who)
    raw = json.loads(catalogue.read_text(encoding="utf-8"))
    key = next(k for k, v in raw.items() if v.get("packages") and v["packages"][0].get("price", 0) > 0)
    pkg = raw[key]["packages"][0]
    try:
        yield TestClient(app), who, catalogue, key, pkg["label"], pkg["price"]
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_user, None)


def _prix(catalogue, key, label):
    raw = json.loads(catalogue.read_text(encoding="utf-8"))
    return next(p["price"] for p in raw[key]["packages"] if p["label"] == label)


def test_membre_propose_le_catalogue_ne_change_pas(ctx):
    c, who, catalogue, key, label, prix = ctx
    r = c.put(f"/planning/prices/{key}", json={"package_label": label, "new_price": round(prix * 2, 2)})
    assert r.status_code == 202 and r.json()["pending"] is True
    assert _prix(catalogue, key, label) == prix


def test_moderation_accepte_puis_le_prix_s_applique(ctx):
    c, who, catalogue, key, label, prix = ctx
    nouveau = round(prix * 1.5, 2)
    c.put(f"/planning/prices/{key}", json={"package_label": label, "new_price": nouveau})
    who["email"] = MOD
    q = c.get("/planning/prices/moderation/queue").json()
    assert q["counts"] == {"submitted": 1} and q["results"][0]["user_email"] == MEMBRE
    pid = q["results"][0]["id"]
    assert c.post(f"/planning/prices/moderation/{pid}/accept", json={}).status_code == 200
    assert _prix(catalogue, key, label) == nouveau
    assert c.post(f"/planning/prices/moderation/{pid}/accept", json={}).status_code == 409   # pas deux fois


def test_moderation_refuse_le_catalogue_ne_change_pas(ctx):
    c, who, catalogue, key, label, prix = ctx
    c.put(f"/planning/prices/{key}", json={"package_label": label, "new_price": round(prix * 2, 2)})
    who["email"] = MOD
    pid = c.get("/planning/prices/moderation/queue").json()["results"][0]["id"]
    assert c.post(f"/planning/prices/moderation/{pid}/reject", json={"message": "Prix d'une autre marque"}).status_code == 200
    assert _prix(catalogue, key, label) == prix
    assert c.get("/planning/prices/moderation/queue?status=rejected").json()["results"][0]["moderator_note"]


def test_la_moderation_corrige_directement(ctx):
    c, who, catalogue, key, label, prix = ctx
    who["email"] = MOD
    r = c.put(f"/planning/prices/{key}", json={"package_label": label, "new_price": round(prix * 1.2, 2)})
    assert r.status_code == 200 and "pending" not in r.json()
    assert _prix(catalogue, key, label) == round(prix * 1.2, 2)


def test_file_de_moderation_reservee(ctx):
    c, who, *_ = ctx
    assert c.get("/planning/prices/moderation/queue").status_code == 403


def test_variation_excessive_refusee_meme_en_proposition(ctx):
    c, who, catalogue, key, label, prix = ctx
    r = c.put(f"/planning/prices/{key}", json={"package_label": label, "new_price": round(prix * 10, 2)})
    assert r.status_code == 422
