"""
build_static_site.py — Construit le site statique de VEGALIM pour Cloudflare.

Montage retenu le 2026-11-27 : les pages pour Google et l'appli React sont
servies par Cloudflare (recettes.sciencaroma.com) ; l'API reste chez
alwaysdata. Ce script produit le dossier à publier :

    <out>/idees.html, idees/<thème>.html, idees/style.css   pages « idées »
    <out>/recette/<id>.html                                   fiches recettes
    <out>/ingredient.html, ingredient/<slug>.html             fiches ingrédients
    <out>/sitemap.xml, robots.txt
    <out>/ui/index.html + assets/, images/…                   appli React (frontend/dist)
    <out>/_headers, _redirects                                en-têtes de sécurité, redirections

Les pages sont produites par les MÊMES fonctions que le serveur
(backend/services/seo_pages.py) : rien à maintenir en double.

Usage (après `cd frontend && VITE_API_URL=https://<api> npm run build`) :
    python scripts/build_static_site.py --out site-statique \\
        --api-origin https://<compte>.alwaysdata.net \\
        --base-url https://recettes.sciencaroma.com

Contenu publié en ligne (recettes et photos des membres, corrections, prix
modérés) : le déploiement le récupère d'abord auprès de l'API
(scripts/contenu_en_ligne.py), dans les mêmes dossiers que sur le serveur.
Les photos de membres acceptées sont alors copiées sous images/recipes/, à la
place de celles du dépôt, comme l'API les sert.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
TURNSTILE = "https://challenges.cloudflare.com"


def csp(api_origin: str) -> str:
    """Même politique que l'appli servie par FastAPI (core/security_headers.py),
    plus l'origine de l'API, désormais sur un autre domaine."""
    return "; ".join([
        "default-src 'self'",
        f"script-src 'self' {TURNSTILE}",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: https:",
        "font-src 'self' data:",
        f"connect-src 'self' {api_origin} {TURNSTILE}",
        f"frame-src {TURNSTILE}",
        "worker-src blob:",
        "object-src 'none'",
        "frame-ancestors 'none'",
        "base-uri 'self'",
        "form-action 'self'",
    ])


def headers_file(api_origin: str) -> str:
    """Fichier _headers de Cloudflare. Le jeton de connexion est gardé dans le
    stockage local du navigateur (l'API est sur un autre domaine) : la CSP est
    la protection principale contre son vol par un script injecté."""
    return "\n".join([
        "/*",
        "  X-Content-Type-Options: nosniff",
        "  X-Frame-Options: DENY",
        "  Referrer-Policy: strict-origin-when-cross-origin",
        "  Permissions-Policy: geolocation=(), microphone=(), camera=(), payment=(), usb=(), interest-cohort=()",
        "  Strict-Transport-Security: max-age=31536000; includeSubDomains",
        f"  Content-Security-Policy: {csp(api_origin)}",
        "/assets/*",
        "  Cache-Control: public, max-age=31536000, immutable",
        "",
    ])


REDIRECTS = "/  /ui/  302\n"


def _origin(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.netloc or parts.path not in ("", "/"):
        raise SystemExit(f"--api-origin doit être une origine https sans chemin : {value!r}")
    return f"https://{parts.netloc}"


def build(out: Path, api_origin: str, base_url: str, frontend_dist: Path | None, limit: int | None = None) -> dict:
    os.environ["APP_BASE_URL"] = base_url
    sys.path.insert(0, str(ROOT))
    from backend.services import seo_pages as sp
    ancienne = sp.ORIGINE_API
    sp.ORIGINE_API = api_origin          # photos des recettes de membres, servies par l'API
    try:
        return _build(sp, out, api_origin, frontend_dist, limit)
    finally:
        sp.ORIGINE_API = ancienne


def _build(sp, out: Path, api_origin: str, frontend_dist: Path | None, limit: int | None) -> dict:
    t0 = time.time()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    def ecrire(rel: str, txt: str) -> None:
        p = out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt, encoding="utf-8", newline="\n")

    base = sp.base_url("")
    sitemap = sp.render_sitemap(base)
    chemins = [urlsplit(u).path for u in re.findall(r"<loc>(.*?)</loc>", sitemap)]
    if limit:
        chemins = chemins[:limit]
    manquants = []
    for chemin in chemins:
        parts = chemin.strip("/").split("/")
        if parts == ["idees"]:
            html, rel = sp.render_index(base), "idees.html"
        elif parts == ["ingredient"]:
            html, rel = sp.render_ingredient_index(base), "ingredient.html"
        elif len(parts) == 2 and parts[0] == "idees":
            html, rel = sp.render_theme(parts[1], base), f"idees/{parts[1]}.html"
        elif len(parts) == 2 and parts[0] == "recette":
            html, rel = sp.render_recipe(parts[1], base), f"recette/{parts[1]}.html"
        elif len(parts) == 2 and parts[0] == "ingredient":
            html, rel = sp.render_ingredient(parts[1], base), f"ingredient/{parts[1]}.html"
        else:
            html, rel = None, chemin
        if html is None:
            manquants.append(chemin)
            continue
        ecrire(rel, html)
    if limit:
        # Essai : le plan du site ne cite que les pages réellement produites
        gardes = set(chemins) - set(manquants)
        sitemap = re.sub(r"\s*<url>.*?</url>",
                         lambda m: m.group(0) if urlsplit(re.search(r"<loc>(.*?)</loc>", m.group(0)).group(1)).path in gardes else "",
                         sitemap, flags=re.S)
    ecrire("sitemap.xml", sitemap)
    ecrire("robots.txt", sp.render_robots(base))
    ecrire("idees/style.css", sp.CSS)

    if frontend_dist is not None:
        index = frontend_dist / "index.html"
        if not index.exists():
            raise SystemExit(f"{index} introuvable : lancer d'abord « npm run build » dans frontend/")
        for item in frontend_dist.iterdir():
            if item.name == "index.html":
                continue
            dest = out / item.name
            shutil.copytree(item, dest, dirs_exist_ok=True) if item.is_dir() else shutil.copy2(item, dest)
        (out / "ui").mkdir(exist_ok=True)
        shutil.copy2(index, out / "ui" / "index.html")

    # Photos de membres acceptées : même adresse que la photo du dépôt, qu'elles
    # remplacent (l'appli et les pages demandent /images/recipes/<slug>.jpg).
    from backend.api.routes.photo_proposals import RECIPE_PHOTO_DIR
    photos = sorted(RECIPE_PHOTO_DIR.glob("*.jpg")) if RECIPE_PHOTO_DIR.is_dir() else []
    if photos:
        (out / "images" / "recipes").mkdir(parents=True, exist_ok=True)
        for p in photos:
            shutil.copy2(p, out / "images" / "recipes" / p.name)

    ecrire("_headers", headers_file(api_origin))
    ecrire("_redirects", REDIRECTS)
    nb = sum(1 for _ in out.rglob("*") if _.is_file())
    return {"pages": len(chemins) - len(manquants), "manquants": manquants, "fichiers": nb,
            "photos_membres": len(photos), "secondes": round(time.time() - t0, 1)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--api-origin", required=True, help="ex. https://vegalim.alwaysdata.net")
    ap.add_argument("--base-url", default="https://recettes.sciencaroma.com")
    ap.add_argument("--frontend-dist", type=Path, default=ROOT / "frontend" / "dist")
    ap.add_argument("--sans-appli", action="store_true", help="pages pour Google seulement")
    ap.add_argument("--limit", type=int, default=None, help="essai : N premières adresses du plan du site")
    a = ap.parse_args()
    res = build(a.out, _origin(a.api_origin), a.base_url.rstrip("/"),
                None if a.sans_appli else a.frontend_dist, a.limit)
    print(f"{res['pages']} pages, {res['fichiers']} fichiers, {res['photos_membres']} photo(s) de membres "
          f"en {res['secondes']} s → {a.out}")
    if res["manquants"]:
        print("Non générées :", ", ".join(res["manquants"][:10]))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
