"""
tests/test_build_static_site.py — Site statique pour Cloudflare : pages et en-têtes de sécurité.

L'appli et les pages pour Google partent sur Cloudflare (montage du 2026-11-27) ;
les en-têtes posés jusqu'ici par FastAPI doivent suivre, dans le fichier _headers.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_static_site", ROOT / "scripts" / "build_static_site.py")
bss = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bss)

API = "https://vegalim.alwaysdata.net"


@pytest.fixture
def site(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text('<script type="module" src="/assets/app.js"></script>', encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    out = tmp_path / "site"
    res = bss.build(out, API, "https://recettes.sciencaroma.com", dist, limit=6)
    return out, res


def test_pages_appli_et_fichiers_cloudflare(site):
    out, res = site
    assert res["manquants"] == [] and res["pages"] == 6
    assert (out / "idees.html").exists() and (out / "idees" / "style.css").exists()
    assert (out / "ui" / "index.html").exists() and (out / "assets" / "app.js").exists()
    assert (out / "sitemap.xml").read_text(encoding="utf-8").count("https://recettes.sciencaroma.com/") >= 6
    assert "/ui/" in (out / "_redirects").read_text(encoding="utf-8")


def test_en_tetes_de_securite(site):
    out, _ = site
    h = (out / "_headers").read_text(encoding="utf-8")
    for attendu in ("X-Frame-Options: DENY", "X-Content-Type-Options: nosniff", "Strict-Transport-Security",
                    "frame-ancestors 'none'", "object-src 'none'", f"connect-src 'self' {API}",
                    "script-src 'self' https://challenges.cloudflare.com"):
        assert attendu in h
    assert "unsafe-eval" not in h
    assert "script-src 'self' 'unsafe-inline'" not in h            # aucun script en ligne autorisé


@pytest.mark.parametrize("mauvaise", ["http://api.exemple.fr", "https://api.exemple.fr/v1", "api.exemple.fr"])
def test_origine_de_l_api_verifiee(mauvaise):
    with pytest.raises(SystemExit):
        bss._origin(mauvaise)
