"""
tests/test_verification_adresse.py — Adresse confirmée avant modération et contributions publiques.

Revue de sécurité 2026-11-27 : sans confirmation, n'importe qui créait un compte
au nom d'autrui, et la première personne inscrite avec l'adresse d'un
administrateur héritait de la modération. Anti-robot Turnstile à l'inscription.
"""
from __future__ import annotations

import io
import json
import re
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.api.main import app

ADMIN = "admin@exemple.fr"
MDP = "Mot-De-Passe-2026"
FILE_MODERATION = "/ingredient-corrections/moderation/queue"


@pytest.fixture
def ctx(monkeypatch):
    """API sur SQLite en mémoire, limiteurs coupés, e-mails retenus dans OUTBOX."""
    import backend.api.routes.auth as auth
    import backend.api.routes.contributions as contributions
    from backend.core.config import settings
    from backend.db import session
    from backend.db.models import Base
    from backend.services import mail_service

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    monkeypatch.setattr(session, "SessionLocal", Session)
    monkeypatch.setattr(session, "DB_AVAILABLE", True)
    monkeypatch.setattr(auth, "check_rate_limit", lambda *a, **k: None)
    monkeypatch.setattr(contributions, "check_rate_limit", lambda *a, **k: None)
    monkeypatch.setattr(settings, "admin_emails", {ADMIN})
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("TURNSTILE_SECRET_KEY", raising=False)
    monkeypatch.setenv("APP_BASE_URL", "https://recettes.exemple.fr/ui")
    mail_service.OUTBOX.clear()
    return TestClient(app), Session, mail_service.OUTBOX


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _inscrire(c, email, **extra):
    r = c.post("/auth/register", json={"email": email, "password": MDP, "age_15_ou_plus": True, **extra})
    assert r.status_code == 201, r.text
    return r.json()["access_token"]


def _jeton_du_lien(outbox, email):
    mails = [m for m in outbox if m["to"] == [email]]
    assert mails, f"aucun e-mail pour {email}"
    return re.search(r"verifier=([\w-]+)", mails[-1]["text"]).group(1)


def test_inscription_envoie_un_lien_et_le_compte_attend_la_confirmation(ctx):
    c, _, outbox = ctx
    tok = _inscrire(c, "lea@exemple.fr")
    assert [m["to"] for m in outbox] == [["lea@exemple.fr"]]
    assert "https://recettes.exemple.fr/ui/#/?verifier=" in outbox[0]["text"]
    assert "48 heures" in outbox[0]["text"]
    moi = c.get("/auth/me", headers=_auth(tok)).json()
    assert moi["email_verified"] is False and moi["is_moderator"] is False


def test_contribution_refusee_puis_acceptee_apres_confirmation(ctx):
    c, _, outbox = ctx
    tok = _inscrire(c, "lea@exemple.fr")
    r = c.post("/contributions", json={"data": {}}, headers=_auth(tok))
    assert r.status_code == 403 and "confirmer" in r.json()["detail"]
    assert c.post("/auth/verify-email", json={"token": _jeton_du_lien(outbox, "lea@exemple.fr")}).status_code == 200
    assert c.get("/auth/me", headers=_auth(tok)).json()["email_verified"] is True
    assert c.post("/contributions", json={"data": {}}, headers=_auth(tok)).status_code == 201


ECRITURES_PUBLIQUES = [
    ("POST", "/contributions", {"data": {}}),
    ("POST", "/contributions/inconnue/submit", {"author_name": "Léa", "consent": True}),
    ("PUT", "/contributions/inconnue/photo", None),
    ("POST", "/photo-proposals/recette-inconnue", None),
    ("POST", "/ingredient-corrections", {}),
    ("PUT", "/avis/recette/recette-inconnue", {"rating": 5}),
    ("POST", "/avis/1/utile", None),
    ("POST", "/avis/1/signaler", {}),
    ("PUT", "/avis/1/reponse", {"text": "Merci"}),
    ("PUT", "/planning/prices/olive_oil", {"package_label": "1L", "new_price": 9}),
]


@pytest.mark.parametrize("methode,chemin,corps", ECRITURES_PUBLIQUES,
                         ids=[f"{m} {p}" for m, p, _ in ECRITURES_PUBLIQUES])
def test_ecritures_publiques_refusees_sans_adresse_confirmee(ctx, methode, chemin, corps):
    from backend.core.auth_deps import UNVERIFIED_DETAIL
    c, _, _ = ctx
    tok = _inscrire(c, "lea@exemple.fr")
    r = c.request(methode, chemin, json=corps, headers=_auth(tok))
    assert r.status_code == 403 and r.json()["detail"] == UNVERIFIED_DETAIL, r.text


def test_lien_a_usage_unique_et_lien_inconnu_refuse(ctx):
    c, _, outbox = ctx
    _inscrire(c, "lea@exemple.fr")
    jeton = _jeton_du_lien(outbox, "lea@exemple.fr")
    assert c.post("/auth/verify-email", json={"token": jeton}).status_code == 200
    assert c.post("/auth/verify-email", json={"token": jeton}).status_code == 400
    assert c.post("/auth/verify-email", json={"token": "x" * 43}).status_code == 400


def test_lien_expire_refuse(ctx):
    c, Session, outbox = ctx
    from backend.db.models import EmailVerificationToken
    _inscrire(c, "lea@exemple.fr")
    jeton = _jeton_du_lien(outbox, "lea@exemple.fr")
    with Session() as db:
        db.query(EmailVerificationToken).update(
            {"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)})
        db.commit()
    assert c.post("/auth/verify-email", json={"token": jeton}).status_code == 400


def test_admin_moderateur_seulement_une_fois_l_adresse_confirmee(ctx):
    c, _, outbox = ctx
    tok = _inscrire(c, ADMIN)
    assert c.get("/auth/me", headers=_auth(tok)).json()["is_moderator"] is False
    assert c.get(FILE_MODERATION, headers=_auth(tok)).status_code == 403
    c.post("/auth/verify-email", json={"token": _jeton_du_lien(outbox, ADMIN)})
    assert c.get("/auth/me", headers=_auth(tok)).json()["is_moderator"] is True
    assert c.get(FILE_MODERATION, headers=_auth(tok)).status_code == 200


def test_occupant_de_l_adresse_admin_evince_par_la_reinitialisation(ctx):
    """Quelqu'un s'inscrit le premier avec l'adresse de l'admin : il n'a aucun
    droit, et le vrai propriétaire reprend le compte par « mot de passe oublié »."""
    import backend.api.routes.auth as auth
    c, _, _ = ctx
    tok_intrus = _inscrire(c, ADMIN)
    assert c.get(FILE_MODERATION, headers=_auth(tok_intrus)).status_code == 403
    auth._store_reset_token("jeton-de-reinitialisation-test", ADMIN)   # lien reçu dans SA boîte
    r = c.post("/auth/reset-password", json={"token": "jeton-de-reinitialisation-test",
                                             "new_password": "Nouveau-Mot-De-Passe-2026"})
    assert r.status_code == 200
    assert c.post("/auth/login", json={"email": ADMIN, "password": MDP}).status_code == 401
    r = c.post("/auth/login", json={"email": ADMIN, "password": "Nouveau-Mot-De-Passe-2026"})
    assert c.get("/auth/me", headers=_auth(r.json()["access_token"])).json()["is_moderator"] is True


def test_renvoi_du_lien_un_par_10_minutes_et_ancien_lien_remplace(ctx):
    c, Session, outbox = ctx
    from backend.db.models import EmailVerificationToken
    tok = _inscrire(c, "lea@exemple.fr")
    premier = _jeton_du_lien(outbox, "lea@exemple.fr")
    r = c.post("/auth/resend-verification", headers=_auth(tok))
    assert r.status_code == 200 and "moins de 10 minutes" in r.json()["message"]
    assert len(outbox) == 1
    with Session() as db:
        db.query(EmailVerificationToken).update(
            {"created_at": datetime.now(timezone.utc) - timedelta(minutes=11)})
        db.commit()
    assert c.post("/auth/resend-verification", headers=_auth(tok)).status_code == 200
    second = _jeton_du_lien(outbox, "lea@exemple.fr")
    assert len(outbox) == 2 and second != premier
    assert c.post("/auth/verify-email", json={"token": premier}).status_code == 400
    assert c.post("/auth/verify-email", json={"token": second}).status_code == 200
    assert c.post("/auth/resend-verification", headers=_auth(tok)).json()["email_verified"] is True


class _ReponseCloudflare(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_turnstile_exige_un_jeton_valide_quand_la_cle_est_configuree(ctx, monkeypatch):
    import urllib.request
    c, _, _ = ctx
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "cle-secrete-de-test")
    envoyes = []

    def faux_cloudflare(url, data=None, timeout=None):
        envoyes.append(data.decode())
        ok = "response=jeton-humain" in data.decode()
        return _ReponseCloudflare(json.dumps({"success": ok}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", faux_cloudflare)
    corps = {"email": "robot@exemple.fr", "password": MDP, "age_15_ou_plus": True}
    assert c.post("/auth/register", json=corps).status_code == 400                       # pas de jeton
    assert c.post("/auth/register", json={**corps, "turnstile_token": "faux"}).status_code == 400
    assert c.post("/auth/register", json={**corps, "turnstile_token": "jeton-humain"}).status_code == 201
    assert len(envoyes) == 2 and all("secret=cle-secrete-de-test" in e for e in envoyes)


def test_turnstile_cloudflare_injoignable_refuse_l_inscription(ctx, monkeypatch):
    import urllib.request
    c, _, _ = ctx
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "cle-secrete-de-test")

    def panne(*a, **k):
        raise TimeoutError("Cloudflare ne répond pas")

    monkeypatch.setattr(urllib.request, "urlopen", panne)
    r = c.post("/auth/register", json={"email": "x@exemple.fr", "password": MDP, "age_15_ou_plus": True, "turnstile_token": "t"})
    assert r.status_code == 400


def test_sans_cle_turnstile_l_inscription_reste_possible(ctx):
    c, _, _ = ctx
    assert c.post("/auth/register", json={"email": "dev@exemple.fr", "password": MDP,
                                          "age_15_ou_plus": True}).status_code == 201


def test_inscription_refusee_sans_la_case_15_ans(ctx):
    c, _, outbox = ctx
    for corps in ({"email": "ado@exemple.fr", "password": MDP},
                  {"email": "ado@exemple.fr", "password": MDP, "age_15_ou_plus": False}):
        r = c.post("/auth/register", json=corps)
        assert r.status_code == 422 and "15 ans" in r.json()["detail"]
    assert outbox == []                                     # aucun compte, aucun e-mail
