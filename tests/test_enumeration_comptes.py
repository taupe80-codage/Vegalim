"""
tests/test_enumeration_comptes.py — Ce que l'API laisse deviner de qui est inscrit (2026-12-01).

- Connexion : même message ET même calcul (argon2) qu'il y ait un compte ou non ;
  avant, une adresse inconnue répondait en quelques millisecondes.
- Inscription : le refus d'une adresse déjà inscrite est assumé (le compte sert
  dès l'inscription), mais le message ne répète pas l'adresse et oriente vers
  la connexion ou « Mot de passe oublié ».
"""
from __future__ import annotations

import pytest

from backend.core import security
from backend.services import user_service
from tests.test_emails_casse import _inscrire, client  # noqa: F401  (fixture)

MDP = "Mot-De-Passe-2026"


@pytest.fixture
def calculs(monkeypatch):
    """Compte les vérifications argon2 réellement faites."""
    n = {"vraies": 0, "a_blanc": 0}
    vraie, a_blanc = user_service.verify_password, user_service.verifier_a_blanc

    def compter_vraie(*a):
        n["vraies"] += 1
        return vraie(*a)

    def compter_a_blanc(*a):
        n["a_blanc"] += 1
        return a_blanc(*a)

    monkeypatch.setattr(user_service, "verify_password", compter_vraie)
    monkeypatch.setattr(user_service, "verifier_a_blanc", compter_a_blanc)
    return n


def _connexion(c, email, mdp=MDP):
    return c.post("/auth/login", json={"email": email, "password": mdp})


def test_connexion_adresse_inconnue_fait_le_meme_calcul(client, calculs):
    assert _inscrire(client, "alice@exemple.fr").status_code == 201
    r_inconnue = _connexion(client, "personne@exemple.fr")
    r_mauvais = _connexion(client, "alice@exemple.fr", "Mauvais-Mot-De-Passe")
    assert r_inconnue.status_code == r_mauvais.status_code == 401
    assert r_inconnue.json() == r_mauvais.json()
    assert calculs == {"vraies": 1, "a_blanc": 1}


def test_connexion_compte_desactive_fait_le_meme_calcul(client, calculs):
    from backend.db import session
    from backend.db.models import User
    assert _inscrire(client, "bob@exemple.fr").status_code == 201
    with session.SessionLocal() as db:
        db.query(User).filter(User.email == "bob@exemple.fr").update({"is_active": False})
        db.commit()
    assert _connexion(client, "bob@exemple.fr").status_code == 401
    assert calculs["a_blanc"] == 1


def test_verifier_a_blanc_fait_un_vrai_calcul_argon2(monkeypatch):
    appels = []
    monkeypatch.setattr(security, "_empreinte_leurre", None)
    vraie = security.verify_password
    monkeypatch.setattr(security, "verify_password", lambda p, h: appels.append(h) or vraie(p, h))
    security.verifier_a_blanc("n'importe quoi")
    security.verifier_a_blanc("autre chose")
    assert len(appels) == 2 and appels[0].startswith("$argon2id$")   # même profil que les vrais comptes
    assert appels[0] == appels[1]                  # empreinte leurre calculée une seule fois


def test_inscription_adresse_deja_inscrite(client):
    assert _inscrire(client, "carole@exemple.fr").status_code == 201
    r = _inscrire(client, "Carole@Exemple.fr", "Autre-Mot-De-Passe-2026")
    assert r.status_code == 409
    detail = r.json()["detail"]
    assert "carole" not in detail.lower()          # l'adresse n'est pas répétée
    assert "Mot de passe oublié" in detail
