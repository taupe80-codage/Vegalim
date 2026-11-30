"""
tests/test_allergies_sante.py — Allergies = données de santé (CNIL) : consentement et chiffrement.

Avant le 2026-11-27, les allergies étaient enregistrées sans consentement et en clair.
"""
from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.main import app


@pytest.fixture
def ctx(monkeypatch):
    import backend.api.routes.auth as auth
    from backend.core import encryption
    from backend.db import session
    from backend.db.models import Base
    monkeypatch.setenv("HEALTH_DATA_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(encryption, "_fernet", None)          # relire la clé de test
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(session, "SessionLocal", sessionmaker(bind=engine, autocommit=False, autoflush=False))
    monkeypatch.setattr(session, "DB_AVAILABLE", True)
    monkeypatch.setattr(auth, "check_rate_limit", lambda *a, **k: None)
    c = TestClient(app)
    tok = c.post("/auth/register", json={"email": "lea@exemple.fr", "password": "Mot-De-Passe-2026",
                                         "age_15_ou_plus": True}).json()["access_token"]
    yield c, {"Authorization": f"Bearer {tok}"}, engine
    monkeypatch.setattr(encryption, "_fernet", None)


def test_allergies_refusees_sans_consentement(ctx):
    c, h, _ = ctx
    r = c.post("/profil/update", json={"allergies": ["arachide"]}, headers=h)
    assert r.status_code == 403
    assert c.post("/profil/update", json={"allergies": []}, headers=h).status_code == 200   # effacer reste permis


def test_allergies_chiffrees_puis_effacees_au_retrait_du_consentement(ctx):
    c, h, engine = ctx
    assert c.patch("/profil/consent", json={"health_consent": True}, headers=h).status_code == 200
    assert c.post("/profil/update", json={"allergies": ["arachide", "sésame"]}, headers=h).status_code == 200
    assert c.get("/profil/", headers=h).json()["allergies"] == ["arachide", "sésame"]
    with engine.connect() as con:
        brut = con.execute(text("SELECT allergies FROM user_profiles")).scalar()
    assert "arachide" not in brut and brut.startswith("gAAAA")        # jeton Fernet, pas du texte clair
    assert c.patch("/profil/consent", json={"health_consent": False}, headers=h).status_code == 200
    assert c.get("/profil/", headers=h).json()["allergies"] in ([], None)


def test_valeur_enregistree_en_clair_avant_le_chiffrement_reste_lisible(ctx):
    from backend.core.encryption import EncryptedJSON
    t = EncryptedJSON()
    assert t.process_result_value('["gluten"]', None) == ["gluten"]      # ancienne valeur en clair
    assert t.process_result_value(t.process_bind_param(["gluten"], None), None) == ["gluten"]
    assert t.process_result_value(None, None) is None
