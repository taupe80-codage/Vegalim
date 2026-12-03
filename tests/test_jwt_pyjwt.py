"""
tests/test_jwt_pyjwt.py — Jetons de connexion avec PyJWT (python-jose retiré le 2026-11-27).

python-jose 3.5.0 avait une faille sans correctif (validation des clés
asymétriques dans HMAC) et tirait ecdsa, faillible lui aussi.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

import jwt as pyjwt

from backend.core import jwt_handler as jh


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _jeton_hs256_a_la_main(claims: dict, secret: str, alg: str = "HS256") -> str:
    """Jeton au format standard, tel que python-jose l'émettait : les sessions
    ouvertes avant le changement de bibliothèque doivent rester valides."""
    head = _b64(json.dumps({"alg": alg, "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64(json.dumps(claims, separators=(",", ":")).encode())
    sig = hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()
    return f"{head}.{body}.{_b64(sig)}"


def test_aller_retour():
    claims = jh.verify_token(jh.create_token({"email": "lea@exemple.fr", "name": "Léa"}))
    assert claims["email"] == "lea@exemple.fr" and claims["name"] == "Léa" and claims["exp"] > time.time()


def test_jeton_emis_avant_le_changement_de_bibliotheque_reste_valide():
    t = _jeton_hs256_a_la_main({"email": "lea@exemple.fr", "exp": int(time.time()) + 3600}, jh.SECRET)
    assert jh.verify_token(t)["email"] == "lea@exemple.fr"


def test_jetons_refuses():
    futur = int(time.time()) + 3600
    refuses = {
        "expiré": _jeton_hs256_a_la_main({"email": "a@x.fr", "exp": int(time.time()) - 5}, jh.SECRET),
        "autre clé": _jeton_hs256_a_la_main({"email": "a@x.fr", "exp": futur}, "une-autre-cle-tout-aussi-longue-0123456789"),
        "sans expiration": _jeton_hs256_a_la_main({"email": "a@x.fr"}, jh.SECRET),
        "algorithme none": pyjwt.encode({"email": "a@x.fr", "exp": futur}, None, algorithm="none"),
        "algorithme HS512": pyjwt.encode({"email": "a@x.fr", "exp": futur}, jh.SECRET, algorithm="HS512"),
        "illisible": "abc.def.ghi",
        "vide": "",
    }
    acceptes = [nom for nom, t in refuses.items() if jh.verify_token(t) is not None]
    assert acceptes == []
