"""
tests/test_cycle_sans_adresse.py — Phase du cycle et ménopause hors de l'adresse.

Constaté le 2026-12-04 en rédigeant le registre des traitements : la page Cycle
appelait GET /recettes?cycle_phase=luteal et /recettes/graph/cycle/luteal. La
phase (donnée de santé) restait 14 jours dans le journal d'accès d'alwaysdata,
avec l'adresse IP, alors que la politique de confidentialité dit le contraire.
Les routes POST rendent le même résultat avec la donnée dans le corps.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app

client = TestClient(app)


def _ids(r):
    assert r.status_code == 200, r.text
    return [x["id"] for x in r.json()["results"]]


@pytest.mark.parametrize("phase", ["menstrual", "follicular", "ovulatory", "luteal"])
def test_meme_resultat_que_la_route_get(phase):
    get = client.get("/recettes", params={"cycle_phase": phase, "limit": 500, "include_components": True})
    post = client.post("/recettes/cycle", json={"phase": phase, "limit": 500, "include_components": True})
    assert _ids(post) == _ids(get) and _ids(post)


def test_menopause_meme_resultat():
    get = client.get("/recettes", params={"menopause": True, "limit": 500})
    post = client.post("/recettes/cycle", json={"menopause": True, "limit": 500})
    assert _ids(post) == _ids(get) and _ids(post)


def test_ingredients_de_la_phase():
    get = client.get("/recettes/graph/cycle/luteal").json()
    post = client.post("/recettes/graph/cycle", json={"phase": "luteal"}).json()
    assert post == get and post["count"] > 0


def test_phase_inconnue_refusee():
    assert client.post("/recettes/cycle", json={"phase": "pas-une-phase"}).status_code == 422
    assert client.post("/recettes/graph/cycle", json={"phase": "pas-une-phase"}).status_code == 400


def test_le_front_n_envoie_plus_la_phase_dans_l_adresse():
    from pathlib import Path
    racine = Path(__file__).resolve().parent.parent / "frontend" / "src"
    page = (racine / "pages" / "CyclePage.jsx").read_text(encoding="utf-8")
    api = (racine / "api.js").read_text(encoding="utf-8")
    assert "cycle_phase:" not in page and "menopause: true, limit" not in page.replace("cycleApi.recipes({ menopause: true, limit", "")
    assert "/recettes/graph/cycle/${" not in api
