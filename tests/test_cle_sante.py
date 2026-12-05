"""
tests/test_cle_sante.py — Changement de la clé des données de santé (2026-12-05).

HEALTH_DATA_KEY=« nouvelle,ancienne » : la nouvelle chiffre, les deux
déchiffrent, le rechiffrement passe tout sous la nouvelle ; une valeur
qu'aucune clé ne déchiffre n'est jamais réécrite.
"""
from __future__ import annotations

import pytest
from cryptography.fernet import Fernet, InvalidToken
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.main import app
from backend.core import encryption
from backend.services import cle_sante

A, B, C = (Fernet.generate_key().decode() for _ in range(3))


def _cle(monkeypatch, valeur):
    monkeypatch.setenv("HEALTH_DATA_KEY", valeur)
    monkeypatch.setattr(encryption, "_fernet", None)       # relire la variable


def _brut(engine, col):
    with engine.connect() as con:
        return con.execute(text(f"SELECT {col} FROM user_profiles")).scalar()


@pytest.fixture
def base(monkeypatch):
    from backend.db import session
    from backend.db.models import Base, User, UserProfile
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    monkeypatch.setattr(session, "SessionLocal", Session)
    monkeypatch.setattr(session, "DB_AVAILABLE", True)
    _cle(monkeypatch, A)
    with Session() as db:
        db.add(User(email="lea@exemple.fr", password_hash="x"))
        db.add(UserProfile(user_email="lea@exemple.fr", allergies=["arachide"],
                           health_goal="anémie", cycle_phase=None, health_consent=True))
        db.commit()
    yield engine, Session
    monkeypatch.setattr(encryption, "_fernet", None)


def _profil(Session):
    from backend.db.models import UserProfile
    with Session() as db:
        p = db.query(UserProfile).one()
        return p.allergies, p.health_goal


def test_rotation_complete(base, monkeypatch):
    engine, Session = base
    avant = _brut(engine, "health_goal")
    Fernet(A.encode()).decrypt(avant.encode())                  # sous la clé A

    _cle(monkeypatch, f"{B},{A}")                                # étape 1 : nouvelle,ancienne
    assert _profil(Session) == (["arachide"], "anémie")          # lisible avant rechiffrement
    with Session() as db:
        bilan = cle_sante.rechiffrer(db)
    assert bilan["rechiffrees"] == 2 and bilan["anciennes_cles"] == 2 and bilan["illisibles"] == 0
    for col in ("allergies", "health_goal"):
        brut = _brut(engine, col)
        Fernet(B.encode()).decrypt(brut.encode())
        with pytest.raises(InvalidToken):
            Fernet(A.encode()).decrypt(brut.encode())
    with Session() as db:
        e = cle_sante.etat(db)
    assert e["cle_actuelle"] == 2 and e["anciennes_cles"] == 0 and e["peut_retirer_anciennes_cles"]

    _cle(monkeypatch, B)                                         # étape 3 : ancienne retirée
    assert _profil(Session) == (["arachide"], "anémie")
    with Session() as db:
        assert cle_sante.rechiffrer(db)["rechiffrees"] == 0      # rien à refaire


def test_valeur_en_clair_chiffree(base, monkeypatch):
    engine, Session = base
    with engine.begin() as con:
        con.execute(text("UPDATE user_profiles SET cycle_phase = 'folliculaire'"))
    with Session() as db:
        bilan = cle_sante.rechiffrer(db)
    assert bilan["en_clair"] == 1 and bilan["rechiffrees"] == 1
    assert _brut(engine, "cycle_phase").startswith("gAAAA")
    from backend.db.models import UserProfile
    with Session() as db:
        assert db.query(UserProfile).one().cycle_phase == "folliculaire"


def test_cle_inconnue_jamais_reecrite(base, monkeypatch):
    engine, Session = base
    avant = _brut(engine, "health_goal")
    _cle(monkeypatch, C)                                         # ancienne clé retirée trop tôt
    assert _profil(Session) == (None, None)                     # pas de jeton affiché comme valeur
    with Session() as db:
        bilan = cle_sante.rechiffrer(db)
        e = cle_sante.etat(db)
    assert bilan["illisibles"] == 2 and bilan["rechiffrees"] == 0
    assert not e["peut_retirer_anciennes_cles"]
    assert _brut(engine, "health_goal") == avant                # intact : remettre la clé suffit
    _cle(monkeypatch, f"{C},{A}")
    assert _profil(Session) == (["arachide"], "anémie")


def test_au_demarrage_rechiffre(base, monkeypatch):
    engine, Session = base
    _cle(monkeypatch, f"{B},{A}")
    cle_sante.au_demarrage()
    Fernet(B.encode()).decrypt(_brut(engine, "allergies").encode())


def test_sans_cle_rien(base, monkeypatch):
    _, Session = base
    monkeypatch.delenv("HEALTH_DATA_KEY")
    monkeypatch.setattr(encryption, "_fernet", None)
    with Session() as db:
        assert cle_sante.rechiffrer(db)["erreur"]
    cle_sante.au_demarrage()                                     # ne lève rien


@pytest.fixture
def admin():
    from backend.core.auth_deps import require_admin
    app.dependency_overrides[require_admin] = lambda: {"email": "admin@exemple.fr"}
    yield TestClient(app)
    app.dependency_overrides.pop(require_admin, None)


def test_route_etat_sans_cle_ni_valeur(base, admin, monkeypatch):
    _cle(monkeypatch, f"{B},{A}")
    r = admin.get("/admin/cle-sante")
    assert r.status_code == 200
    corps = r.text
    assert A not in corps and B not in corps and "arachide" not in corps and "gAAAA" not in corps
    assert r.json()["anciennes_cles"] == 2
    r = admin.post("/admin/cle-sante/rechiffrer")
    assert r.status_code == 200 and r.json()["rechiffrees"] == 2
    assert admin.get("/admin/cle-sante").json()["peut_retirer_anciennes_cles"] is True


def test_routes_reservees_a_l_administration():
    c = TestClient(app)
    assert c.get("/admin/cle-sante").status_code in (401, 403)
    assert c.post("/admin/cle-sante/rechiffrer").status_code in (401, 403)
