"""
tests/test_comptes_premium.py — Trois niveaux d'accès (décision du 2026-12-05).

  sans compte     : accueil, recherche, fiches recettes et ingrédients ;
  compte gratuit  : + profil, favoris, Mon frigo, avis et propositions ;
  compte Premium  : tout le reste (planning, courses, nutrition, cycle,
                    version vegan, versions modifiées, « Sur place »…).

Le serveur refuse 401 sans compte et 402 sans Premium : le verrou du site
seul se contournerait en appelant l'API.
"""
from __future__ import annotations

from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.main import app
from backend.core.auth_deps import get_user
from backend.db.models import Base, User
from backend.db.session import get_db

pytestmark = pytest.mark.verrous

FREE = "gratuit@exemple.com"
PREM = "premium@exemple.com"
FAM = "famille@exemple.com"
MOD = "moderation@exemple.com"
RID = "curry_aubergine_sri_lanka_bf8bcd"

PREMIUM_ROUTES = [
    ("GET", "/planning/mealplan"),
    ("POST", "/planning/mealplan/export_ics"),
    ("POST", "/planning/mealplan/replace"),
    ("POST", "/planning/shopping_list"),
    ("POST", "/planning/shopping_list_from_recipes"),
    ("GET", "/planning/seasonal?month=1"),
    ("POST", "/planning/batch_session"),
    ("POST", "/planning/week_cost"),
    ("POST", "/planning/week_balance"),
    ("POST", "/planning/week_carbon"),
    ("POST", "/planning/daily_nutrition"),
    ("POST", "/planning/diversity_score"),
    ("POST", "/recettes/cycle"),
    ("POST", "/recettes/recommend"),
    ("POST", f"/recettes/{RID}/variante"),
    ("POST", "/recettes/score/unified"),
    ("POST", "/nutrition/ajr_score"),
    ("POST", "/nutrition/detect_deficiencies"),
    ("POST", "/nutrition/cycle_score"),
    ("POST", "/nutrition/alerts"),
    ("GET", "/recettes/graph/ingredient/tofu"),
    ("POST", "/recettes/graph/cycle"),
    ("GET", "/recettes/graph/cycle/luteal"),
    ("POST", "/recettes/graph/analyze"),
    ("POST", f"/recettes/{RID}/personnaliser"),
    ("GET", f"/recettes/{RID}/remplacements?ingredient=eggplant_raw"),
    ("GET", "/mes-versions"),
    ("GET", f"/mes-versions/{RID}"),
    ("PUT", f"/mes-versions/{RID}"),
    ("DELETE", f"/mes-versions/{RID}"),
    ("POST", "/frigo/rapide"),
]

ACCOUNT_ROUTES = [
    ("GET", "/frigo/coverage?keys=tofu"),
    ("POST", "/frigo/suggestions"),
    ("POST", "/frigo/manquants"),
    ("GET", "/profil/"),
]

PUBLIC_ROUTES = [
    ("GET", "/recettes/search?q=curry"),
    ("GET", f"/recettes/{RID}"),
    ("GET", f"/recettes/{RID}/similaires"),
    ("GET", "/ingredients/search?q=tofu"),
    ("GET", "/ingredients/tofu_plain_pre_packaged/fiche"),
]


@pytest.fixture
def env(monkeypatch):
    from backend.api.routes import frigo, recipe_versions, recipes
    for mod in (frigo, recipe_versions, recipes):
        if hasattr(mod, "check_rate_limit"):
            monkeypatch.setattr(mod, "check_rate_limit", lambda *a, **k: None)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        db.add(User(email=FREE, password_hash="x"))
        db.add(User(email=PREM, password_hash="x", plan="premium"))
        db.add(User(email=FAM, password_hash="x", plan="famille"))
        db.add(User(email=MOD, password_hash="x"))
        db.commit()

    def _db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _db
    client = TestClient(app)

    def call(method, path, as_=None):
        if as_ is None:
            app.dependency_overrides.pop(get_user, None)
        else:
            app.dependency_overrides[get_user] = lambda: {"email": as_}
        body = {} if method in ("POST", "PUT") else None
        return client.request(method, path, json=body)

    try:
        yield call, Session
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_user, None)


@pytest.mark.parametrize("method,path", PREMIUM_ROUTES)
def test_fonction_premium_refusee_sans_compte_et_au_compte_gratuit(env, method, path):
    call, _ = env
    assert call(method, path).status_code == 401
    r = call(method, path, as_=FREE)
    assert r.status_code == 402, r.text
    assert r.json()["detail"] == "Fonction réservée au compte Premium."


@pytest.mark.parametrize("method,path", PREMIUM_ROUTES)
def test_fonction_premium_ouverte_au_premium(env, method, path):
    call, _ = env
    assert call(method, path, as_=PREM).status_code not in (401, 402, 403)


@pytest.mark.parametrize("method,path", ACCOUNT_ROUTES)
def test_compte_gratuit_suffit_pour_profil_et_frigo(env, method, path):
    call, _ = env
    assert call(method, path).status_code == 401
    assert call(method, path, as_=FREE).status_code not in (401, 402, 403)


@pytest.mark.parametrize("method,path", PUBLIC_ROUTES)
def test_recherche_et_fiches_restent_publiques(env, method, path):
    call, _ = env
    assert call(method, path).status_code == 200


def test_plan_famille_et_moderation_ont_le_premium(env, monkeypatch):
    from datetime import datetime, timezone
    from backend.core.config import settings
    call, Session = env
    assert call("GET", "/planning/seasonal?month=3", as_=FAM).status_code == 200
    monkeypatch.setattr(settings, "admin_emails", {MOD})
    # adresse de modération non confirmée : pas de droits (ni de Premium)
    assert call("GET", "/planning/seasonal?month=3", as_=MOD).status_code == 402
    with Session() as db:
        db.get(User, MOD).email_verified_at = datetime.now(timezone.utc)
        db.commit()
    assert call("GET", "/planning/seasonal?month=3", as_=MOD).status_code == 200


def test_auth_me_donne_le_plan(env):
    call, _ = env
    me = call("GET", "/auth/me", as_=FREE).json()
    assert (me["plan"], me["is_premium"]) == ("free", False)
    me = call("GET", "/auth/me", as_=PREM).json()
    assert (me["plan"], me["is_premium"]) == ("premium", True)


def test_script_active_et_retire_le_premium(env, monkeypatch, capsys):
    import scripts.comptes_premium as cp
    call, Session = env

    @contextmanager
    def _session():
        db = Session()
        try:
            yield db
            db.commit()
        finally:
            db.close()

    monkeypatch.setattr(cp, "db_session", _session)
    assert call("GET", "/mes-versions", as_=FREE).status_code == 402
    assert cp.main(["activer", FREE.upper()]) == 0
    assert call("GET", "/mes-versions", as_=FREE).status_code == 200
    assert cp.main(["liste"]) == 0
    assert FREE in capsys.readouterr().out
    assert cp.main(["retirer", FREE]) == 0
    assert call("GET", "/mes-versions", as_=FREE).status_code == 402
    assert cp.main(["activer", "inconnu@exemple.com"]) == 1
