"""
tests/test_retention_comptes.py — Comptes inactifs : avertis après 3 ans, supprimés 30 jours plus tard.

Durée de conservation annoncée dans la politique de confidentialité (même règle
que Sciencaroma). Ajouté le 2026-11-27.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.main import app

MAINTENANT = datetime(2030, 6, 1, tzinfo=timezone.utc)
IL_Y_A = lambda **kw: MAINTENANT - timedelta(**kw)          # noqa: E731


@pytest.fixture
def ctx(monkeypatch):
    import backend.api.routes.auth as auth
    from backend.db import session
    from backend.db.models import Base
    from backend.services import mail_service
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    monkeypatch.setattr(session, "SessionLocal", Session)
    monkeypatch.setattr(session, "DB_AVAILABLE", True)
    monkeypatch.setattr(auth, "check_rate_limit", lambda *a, **k: None)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    mail_service.OUTBOX.clear()
    return Session, mail_service.OUTBOX


def _compte(Session, email, cree, connecte=None, averti=None):
    from backend.db.models import User, Notification
    with Session() as db:
        db.add(User(email=email, password_hash="x", created_at=cree, updated_at=cree,
                    last_login_at=connecte, inactivity_warned_at=averti))
        db.add(Notification(user_email=email, kind="test", title="titre", created_at=cree))
        db.commit()


def _emails(Session):
    from backend.db.models import User
    with Session() as db:
        return sorted(e for (e,) in db.query(User.email))


def test_simulation_ne_touche_a_rien(ctx):
    from backend.services.account_retention import purge_inactive
    Session, outbox = ctx
    _compte(Session, "ancien@exemple.fr", cree=IL_Y_A(days=365 * 4))
    r = purge_inactive(dry_run=True, now=MAINTENANT)
    assert (r["simulation"], r["avertis"], r["supprimes"]) == (True, 1, 0)
    assert outbox == [] and _emails(Session) == ["ancien@exemple.fr"]


def test_avertissement_puis_suppression_30_jours_plus_tard(ctx):
    from backend.db.models import Notification
    from backend.services.account_retention import purge_inactive
    Session, outbox = ctx
    _compte(Session, "inactif@exemple.fr", cree=IL_Y_A(days=365 * 5), connecte=IL_Y_A(days=365 * 3 + 10))
    _compte(Session, "actif@exemple.fr", cree=IL_Y_A(days=365 * 5), connecte=IL_Y_A(days=20))
    _compte(Session, "recent@exemple.fr", cree=IL_Y_A(days=100))

    r = purge_inactive(dry_run=False, now=MAINTENANT)                 # 1er passage : avertissement
    assert (r["avertis"], r["supprimes"]) == (1, 0)
    assert [m["to"] for m in outbox] == [["inactif@exemple.fr"]]
    assert "30 jours" in outbox[0]["subject"] and "VEGALIM" in outbox[0]["subject"]

    r = purge_inactive(dry_run=False, now=MAINTENANT + timedelta(days=10))   # trop tôt
    assert (r["avertis"], r["supprimes"]) == (0, 0)

    r = purge_inactive(dry_run=False, now=MAINTENANT + timedelta(days=31))   # délai écoulé
    assert r["supprimes"] == 1
    assert _emails(Session) == ["actif@exemple.fr", "recent@exemple.fr"]
    with Session() as db:                                               # données liées effacées aussi
        assert db.query(Notification).filter(Notification.user_email == "inactif@exemple.fr").count() == 0


def test_une_connexion_annule_l_avertissement(ctx):
    from backend.core.security import hash_password
    from backend.db.models import User
    from backend.services.account_retention import purge_inactive
    Session, _ = ctx
    _compte(Session, "revenu@exemple.fr", cree=IL_Y_A(days=365 * 4), averti=IL_Y_A(days=40))
    with Session() as db:
        db.query(User).update({User.password_hash: hash_password("Mot-De-Passe-2026")})
        db.commit()
    c = TestClient(app)
    assert c.post("/auth/login", json={"email": "revenu@exemple.fr", "password": "Mot-De-Passe-2026"}).status_code == 200
    with Session() as db:
        u = db.query(User).one()
        assert u.inactivity_warned_at is None and u.last_login_at is not None
    assert purge_inactive(dry_run=False)["supprimes"] == 0
    assert _emails(Session) == ["revenu@exemple.fr"]


def test_route_d_administration_reservee(ctx):
    c = TestClient(app)
    assert c.post("/admin/purge-inactive").status_code in (401, 403)
