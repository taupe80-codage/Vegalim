"""
tests/test_retention.py — Durées de conservation (RGPD art. 5-1-e).

L'historique passif (vues) part après 180 jours, les avis j'aime / je n'aime pas
restent ; les notifications partent après 90 jours.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db.models import Base, Notification, RecipeHistory, User
from backend.services.retention import RETENTION_DAYS, purge_expired_data


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    session.add(User(email="a@exemple.com", password_hash="x"))
    session.commit()
    yield session
    session.close()


def test_purge_historique_et_notifications(db):
    now = datetime.now(timezone.utc)
    old_h = now - timedelta(days=RETENTION_DAYS["history_passive"] + 1)
    old_n = now - timedelta(days=RETENTION_DAYS["notifications"] + 1)
    db.add_all([
        RecipeHistory(user_email="a@exemple.com", recipe_id="r1", action="view", created_at=old_h),
        RecipeHistory(user_email="a@exemple.com", recipe_id="r2", action="view", created_at=now),
        RecipeHistory(user_email="a@exemple.com", recipe_id="r3", action="like", created_at=old_h),
        Notification(user_email="a@exemple.com", kind="k", title="vieille", created_at=old_n),
        Notification(user_email="a@exemple.com", kind="k", title="récente", created_at=now),
    ])
    db.commit()

    counts = purge_expired_data(db)

    assert counts["history_passive"] == 1 and counts["notifications"] == 1
    left = {(h.recipe_id, h.action) for h in db.query(RecipeHistory)}
    assert left == {("r2", "view"), ("r3", "like")}
    assert [n.title for n in db.query(Notification)] == ["récente"]


def test_purge_liens_de_confirmation_expires(db):
    """Lien de confirmation : 48 heures, annoncé dans la politique de confidentialité."""
    from backend.db.models import EmailVerificationToken
    now = datetime.now(timezone.utc)
    db.add_all([
        EmailVerificationToken(token_hash="a" * 64, email="a@exemple.com",
                               expires_at=now - timedelta(hours=1)),
        EmailVerificationToken(token_hash="b" * 64, email="a@exemple.com",
                               expires_at=now + timedelta(hours=1)),
    ])
    db.commit()

    counts = purge_expired_data(db)

    assert counts["verify_tokens"] == 1
    assert [t.token_hash for t in db.query(EmailVerificationToken)] == ["b" * 64]


def test_suppression_du_compte_efface_l_historique_de_repli(tmp_path, monkeypatch):
    """Le repli JSON de l'historique porte l'adresse dans son nom : il part avec le compte."""
    import backend.engine.reco_engine.learning as learning
    monkeypatch.setattr(learning, "_HISTORY_DIR", tmp_path)
    fichier = tmp_path / "a_at_exemple_com.json"
    fichier.write_text("{}", encoding="utf-8")
    assert learning.delete_history_file("a@exemple.com") is True
    assert not fichier.exists()
    assert learning.delete_history_file("a@exemple.com") is False
