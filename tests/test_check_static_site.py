"""
tests/test_check_static_site.py — Le contrôle d'après déploiement, sur un faux Cloudflare local.

Le serveur de test reproduit ce que fait Cloudflare Pages avec le dossier
produit par build_static_site.py : adresses sans .html, fichier _headers,
redirection de l'accueil (_redirects).
"""
from __future__ import annotations

import importlib.util
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _charger(nom):
    spec = importlib.util.spec_from_file_location(nom, ROOT / "scripts" / f"{nom}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bss, chk = _charger("build_static_site"), _charger("check_static_site")
API = "https://vegalim.alwaysdata.net"


def _regles_headers(site: Path) -> dict[str, list[tuple[str, str]]]:
    regles, motif = {}, None
    for ligne in (site / "_headers").read_text(encoding="utf-8").splitlines():
        if ligne and not ligne.startswith(" "):
            motif = ligne.strip()
            regles[motif] = []
        elif ligne.strip() and motif:
            k, v = ligne.strip().split(":", 1)
            regles[motif].append((k.strip(), v.strip()))
    return regles


class _FauxPages(SimpleHTTPRequestHandler):
    regles: dict = {}
    retirer_csp = False

    def log_message(self, *a):
        pass

    def end_headers(self):
        for motif, en_tetes in self.regles.items():
            if motif == "/*" or self.path.startswith(motif.rstrip("*")):
                for k, v in en_tetes:
                    if not (self.retirer_csp and k == "Content-Security-Policy"):
                        self.send_header(k, v)
        super().end_headers()

    def do_GET(self):
        chemin = self.path.split("?")[0]
        if chemin == "/":
            self.send_response(302)
            self.send_header("Location", "/ui/")
            self.end_headers()
            return
        racine = Path(self.directory)
        if not Path(chemin).suffix and not chemin.endswith("/") and (racine / (chemin.lstrip("/") + ".html")).exists():
            self.path = chemin + ".html"
        return super().do_GET()


@pytest.fixture
def faux_cloudflare(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text('<div id="root"></div><script type="module" src="/assets/app.js"></script>', encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    import shutil
    shutil.copytree(ROOT / "frontend" / "public" / "images", dist / "images")   # comme le build Vite
    site = tmp_path / "site"
    bss.build(site, API, "https://recettes.sciencaroma.com", dist, limit=150)
    handler = type("H", (_FauxPages,), {"regles": _regles_headers(site)})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(handler, directory=str(site)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", handler
    srv.shutdown()


def test_site_conforme(faux_cloudflare, monkeypatch):
    base, _ = faux_cloudflare
    monkeypatch.setattr(chk, "PAUSE", 0)
    assert chk.controler(base, API) == []


def test_csp_absente_detectee(faux_cloudflare, monkeypatch):
    base, handler = faux_cloudflare
    monkeypatch.setattr(chk, "PAUSE", 0)
    handler.retirer_csp = True
    erreurs = chk.controler(base, API)
    assert any("en-têtes de sécurité" in e for e in erreurs)


def test_problemes_en_tetes():
    bons = {"x-content-type-options": "nosniff", "x-frame-options": "DENY",
            "strict-transport-security": "max-age=31536000", "referrer-policy": "strict-origin-when-cross-origin",
            "content-security-policy": bss.csp(API)}
    assert chk.problemes_en_tetes(bons, API) == []
    assert chk.problemes_en_tetes(bons, "https://autre-api.exemple.fr")
    assert chk.problemes_en_tetes({**bons, "content-security-policy": bss.csp(API) + "; script-src 'self' 'unsafe-eval'"}, API)
