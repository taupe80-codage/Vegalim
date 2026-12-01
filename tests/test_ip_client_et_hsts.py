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
