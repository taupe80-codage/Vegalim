"""
tests/test_ip_client_et_hsts.py — Adresse du visiteur derrière un relais, et HSTS sans Caddy.

Revue de sécurité 2026-11-27 (même mécanisme que Sciencaroma) : derrière un relais,
request.client.host est l'adresse du relais, donc un seul compteur pour tout le
monde ; croire le premier X-Forwarded-For venu permet de contourner la limite.
"""
from __future__ import annotations

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from backend.core import rate_limiter as rl


def _req(xff: str | None = None, peer: str = "10.0.0.5", path: str = "/auth/login") -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "method": "POST", "path": path, "headers": headers,
                    "client": (peer, 1234), "query_string": b""})


@pytest.mark.parametrize("hops, xff, attendu", [
    (0, "1.2.3.4", "10.0.0.5"),                    # par défaut : en-tête ignoré
    (1, "81.250.1.1", "81.250.1.1"),               # un relais de confiance (Caddy, alwaysdata)
    (1, "6.6.6.6, 81.250.1.1", "81.250.1.1"),      # le client a ajouté une fausse adresse : ignorée
    (2, "6.6.6.6, 81.250.1.1, 172.16.0.2", "81.250.1.1"),
    (3, "81.250.1.1", "81.250.1.1"),               # chaîne trop courte : la DERNIÈRE entrée
    (1, "pas-une-ip", "10.0.0.5"),                 # entrée illisible : adresse du pair
    (1, None, "10.0.0.5"),                          # pas d'en-tête : adresse du pair
])
def test_client_ip(monkeypatch, hops, xff, attendu):
    monkeypatch.setenv("RATE_LIMIT_TRUSTED_HOPS", str(hops))
    assert rl.client_ip(_req(xff)) == attendu


def _req_h(headers: dict[str, str], peer: str = "::1") -> Request:
    return Request({"type": "http", "method": "POST", "path": "/auth/login",
                    "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
                    "client": (peer, 1234), "query_string": b""})


@pytest.mark.parametrize("nom, valeur, attendu", [
    ("x-real-ip", "81.250.1.1", "81.250.1.1"),
    ("x-real-ip", "6.6.6.6, 81.250.1.1", "81.250.1.1"),          # dernière valeur seulement
    ("x-real-ip", "pas-une-ip", "::1"),
    ("forwarded", 'for=6.6.6.6, for="[2001:db8::7]:443";proto=https', "2001:db8::7"),
    ("forwarded", "for=81.250.1.1:5678;proto=https", "81.250.1.1"),
    ("forwarded", "proto=https", "::1"),
])
def test_en_tete_d_adresse_du_relais(monkeypatch, nom, valeur, attendu):
    """alwaysdata n'envoie pas X-Forwarded-For : RATE_LIMIT_IP_HEADER désigne l'en-tête lu."""
    monkeypatch.setenv("RATE_LIMIT_TRUSTED_HOPS", "0")
    monkeypatch.setenv("RATE_LIMIT_IP_HEADER", nom)
    assert rl.client_ip(_req_h({nom: valeur})) == attendu


def test_en_tete_du_relais_avant_un_x_forwarded_for_fabrique(monkeypatch):
    """Mesuré chez alwaysdata : X-Forwarded-For du client transmis tel quel, X-Real-IP écrasé."""
    monkeypatch.setenv("RATE_LIMIT_TRUSTED_HOPS", "1")
    monkeypatch.setenv("RATE_LIMIT_IP_HEADER", "x-real-ip")
    req = _req_h({"x-forwarded-for": "7.7.7.7", "x-real-ip": "2a02:6ea0:7101:1a6:96ff:6fba:c7c6:58c"})
    assert rl.client_ip(req) == "2a02:6ea0:7101:1a6:96ff:6fba:c7c6:58c"


def test_en_tete_d_adresse_ignore_sans_reglage(monkeypatch):
    monkeypatch.delenv("RATE_LIMIT_IP_HEADER", raising=False)
    monkeypatch.setenv("RATE_LIMIT_TRUSTED_HOPS", "0")
    assert rl.client_ip(_req_h({"x-real-ip": "81.250.1.1"})) == "::1"


def test_journal_des_429_nomme_les_en_tetes_sans_leurs_valeurs(monkeypatch, caplog):
    import logging
    logging.disable(logging.NOTSET)
    monkeypatch.delenv("RATE_LIMIT_IP_HEADER", raising=False)
    monkeypatch.setenv("RATE_LIMIT_TRUSTED_HOPS", "0")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.setattr(rl, "_store", type(rl._store)(list))
    req = _req_h({"x-real-ip": "81.250.1.1", "cookie": "session=secret", "authorization": "Bearer jeton"})
    rl.check_rate_limit(req, limit=1, window_seconds=60)
    with caplog.at_level(logging.WARNING, logger=rl.__name__), pytest.raises(HTTPException):
        rl.check_rate_limit(req, limit=1, window_seconds=60)
    ligne = caplog.text
    assert "x-real-ip=81.250.1.1" in ligne and "hdrs=authorization,cookie,x-real-ip" in ligne
    assert "secret" not in ligne and "jeton" not in ligne


def test_le_client_ne_contourne_pas_la_limite_en_changeant_d_adresse(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_TRUSTED_HOPS", "1")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.setattr(rl, "_store", type(rl._store)(list))
    for i in range(3):
        rl.check_rate_limit(_req(f"9.9.9.{i}, 81.250.1.1"), limit=3, window_seconds=60)
    with pytest.raises(HTTPException) as e:
        rl.check_rate_limit(_req("9.9.9.99, 81.250.1.1"), limit=3, window_seconds=60)
    assert e.value.status_code == 429


def test_deux_visiteurs_derriere_le_meme_relais_ont_chacun_leur_compteur(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_TRUSTED_HOPS", "1")
    monkeypatch.setattr(rl, "_store", type(rl._store)(list))
    for _ in range(3):
        rl.check_rate_limit(_req("81.250.1.1"), limit=3, window_seconds=60)
    rl.check_rate_limit(_req("90.40.2.2"), limit=3, window_seconds=60)      # pas bloqué par le premier


def test_hsts_en_production_sur_https_seulement(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.api.main import app
    from backend.core import security_headers
    c = TestClient(app)
    monkeypatch.setattr(security_headers, "_hsts_enabled", lambda: False)
    assert "strict-transport-security" not in c.get("/healthz", headers={"X-Forwarded-Proto": "https"}).headers
    monkeypatch.setattr(security_headers, "_hsts_enabled", lambda: True)
    assert "strict-transport-security" not in c.get("/healthz").headers          # HTTP simple
    r = c.get("/healthz", headers={"X-Forwarded-Proto": "https"})
    assert r.headers["strict-transport-security"].startswith("max-age=31536000")


@pytest.mark.parametrize("chemin, page", [
    ("/ingredient", True), ("/ingredient/tofu", True), ("/idees/style.css", True), ("/recette/abc", True),
    ("/ingredients/search", False), ("/ingredients/tofu/fiche", False), ("/recettes/top", False),
])
def test_csp_des_pages_et_de_l_api(chemin, page):
    from backend.core.security_headers import _is_frontend
    assert _is_frontend(chemin) is page


def test_hsts_toujours_derriere_un_relais_sans_x_forwarded_proto(monkeypatch):
    from fastapi.testclient import TestClient
    from backend.api.main import app
    from backend.core import security_headers
    monkeypatch.setattr(security_headers, "_hsts_enabled", lambda: True)
    monkeypatch.setenv("HSTS_TOUJOURS", "1")
    assert TestClient(app).get("/healthz").headers["strict-transport-security"].startswith("max-age=")


@pytest.mark.parametrize("chemin", ["/healthz", "/health"])
def test_sondes_en_head(chemin):
    """UptimeRobot sonde en HEAD : 405 sur /healthz le 2026-12-04."""
    from fastapi.testclient import TestClient
    from backend.api.main import app
    r = TestClient(app).head(chemin)
    assert r.status_code in (200, 503) and r.content == b""
