"""
tests/test_mots_de_passe_argon2.py — argon2id à la place de passlib (non maintenue), comme Sciencaroma.

Les empreintes bcrypt existantes restent valables et sont remplacées à la connexion.
"""
from __future__ import annotations

import bcrypt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core.security import hash_password, needs_rehash, verify_password


def test_argon2id_et_verification():
    h = hash_password("Mot-De-Passe-2026")
    assert h.startswith("$argon2id$") and "m=19456,t=2,p=1" in h
    assert verify_password("Mot-De-Passe-2026", h) and not verify_password("autre", h)
    assert not needs_rehash(h)
    assert verify_password("x", "") is False and verify_password("x", "n'importe quoi") is False


def test_ancienne_empreinte_bcrypt_toujours_valable():
    ancien = bcrypt.hashpw(b"Mot-De-Passe-2026", bcrypt.gensalt(rounds=4)).decode()
    assert verify_password("Mot-De-Passe-2026", ancien) and not verify_password("faux", ancien)
    assert needs_rehash(ancien)
    long_mdp = "é" * 50                                   # 100 octets : passlib tronquait à 72
    ancien_long = bcrypt.hashpw(long_mdp.encode()[:72], bcrypt.gensalt(rounds=4)).decode()
    assert verify_password(long_mdp, ancien_long)


@pytest.fixture
def c_et_session(monkeypatch):
    import backend.api.routes.auth as auth
    from backend.db import session
    from backend.db.models import Base
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    monkeypatch.setattr(session, "SessionLocal", Session)
    monkeypatch.setattr(session, "DB_AVAILABLE", True)
    monkeypatch.setattr(auth, "check_rate_limit", lambda *a, **k: None)
    from backend.api.main import app
    return TestClient(app), Session


def test_empreinte_bcrypt_remplacee_par_argon2_a_la_connexion(c_et_session):
    from backend.db.models import User
    c, Session = c_et_session
    with Session() as db:
        db.add(User(email="ancien@exemple.fr",
                    password_hash=bcrypt.hashpw(b"Mot-De-Passe-2026", bcrypt.gensalt(rounds=4)).decode()))
        db.commit()
    assert c.post("/auth/login", json={"email": "ancien@exemple.fr", "password": "Mot-De-Passe-2026"}).status_code == 200
    with Session() as db:
        assert db.query(User).one().password_hash.startswith("$argon2id$")
    assert c.post("/auth/login", json={"email": "ancien@exemple.fr", "password": "Mot-De-Passe-2026"}).status_code == 200
