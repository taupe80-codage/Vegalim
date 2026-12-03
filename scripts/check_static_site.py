"""
check_static_site.py — Contrôle du site statique publié (après chaque déploiement).

    python scripts/check_static_site.py https://vegalim.pages.dev --api-origin https://<compte>.alwaysdata.net

Vérifie que l'accueil mène à l'appli, que les pages pour Google, le plan du
site et une photo répondent, et que les en-têtes de sécurité du fichier _headers
sont bien servis (CSP avec l'origine de l'API, HSTS, anti-cadre…). Sort en
erreur au premier problème bloquant ; signale sans bloquer le comportement de
/idees (avec ou sans barre oblique finale, à vérifier au premier déploiement).
"""
from __future__ import annotations

import argparse
import re
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

# Propagation chez Cloudflare : le certificat de l'adresse propre à chaque
# déploiement (<hash>.vegalim.pages.dev) peut prendre plus d'une minute
# (échec « SSLV3_ALERT_HANDSHAKE_FAILURE » le 2026-12-04) : 3 minutes au plus.
ESSAIS, PAUSE = 13, 15

EN_TETES_REQUIS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "strict-transport-security": "max-age=",
    "referrer-policy": "strict-origin-when-cross-origin",
}


class _SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def get(url: str, suivre: bool = True) -> tuple[int, dict, bytes]:
    """(statut, en-têtes en minuscules, corps), avec quelques essais."""
    opener = urllib.request.build_opener() if suivre else urllib.request.build_opener(_SansRedirection)
    req = urllib.request.Request(url, headers={"User-Agent": "VEGALIM-controle-deploiement/1.0"})
    derniere = None
    for essai in range(ESSAIS):
        try:
            with opener.open(req, timeout=30) as r:
                return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
        except urllib.error.HTTPError as e:
            if e.code < 500:
                return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()
            derniere = f"HTTP {e.code}"
        except (urllib.error.URLError, TimeoutError) as e:
            derniere = str(e)
        if essai < ESSAIS - 1:
            time.sleep(PAUSE)
    raise SystemExit(f"✗ {url} injoignable ({derniere})")


def problemes_en_tetes(headers: dict, api_origin: str) -> list[str]:
    """Ce qui manque dans les en-têtes de sécurité d'une page."""
    out = [f"{k} absent ou différent" for k, v in EN_TETES_REQUIS.items() if v not in headers.get(k, "")]
    csp = headers.get("content-security-policy", "")
    if not csp:
        return out + ["content-security-policy absent"]
    connect = re.search(r"connect-src([^;]*)", csp)
    if not connect or api_origin not in connect.group(1):
        out.append(f"connect-src sans l'API ({api_origin}) : l'appli ne pourrait pas l'appeler")
    if "frame-ancestors 'none'" not in csp:
        out.append("frame-ancestors 'none' absent")
    if "'unsafe-eval'" in csp or re.search(r"script-src[^;]*'unsafe-inline'", csp):
        out.append("script-src trop permissif (unsafe-eval / unsafe-inline)")
    return out


def controler(base: str, api_origin: str) -> list[str]:
    base = base.rstrip("/")
    erreurs: list[str] = []

    def note(ok: bool, texte: str):
        print(("✓ " if ok else "✗ ") + texte)
        if not ok:
            erreurs.append(texte)

    s, h, corps = get(f"{base}/")
    note(s == 200 and b'id="root"' in corps, f"accueil → appli ({s})")
    note(not problemes_en_tetes(h, api_origin), "en-têtes de sécurité de l'appli "
         + "; ".join(problemes_en_tetes(h, api_origin)))

    s, h, corps = get(f"{base}/sitemap.xml")
    adresses = re.findall(rb"<loc>(.*?)</loc>", corps)
    note(s == 200 and len(adresses) > 100, f"plan du site ({s}, {len(adresses)} adresses)")
    note(get(f"{base}/robots.txt")[0] == 200, "robots.txt")

    s_brut, h_brut, _ = get(f"{base}/idees", suivre=False)
    print(f"  /idees : {s_brut}" + (f" → {h_brut.get('location')}" if 300 <= s_brut < 400 else "")
          + "  (200 attendu ; une redirection vers /idees/ contredit l'adresse de référence des pages)")
    s, h, corps = get(f"{base}/idees")
    note(s == 200 and b"<h1" in corps, f"page « idées » ({s})")
    note(not problemes_en_tetes(h, api_origin), "en-têtes de sécurité des pages pour Google "
         + "; ".join(problemes_en_tetes(h, api_origin)))

    recette = next((a.decode() for a in adresses if b"/recette/" in a), None)
    if recette:
        s, _, corps = get(base + urlsplit(recette).path)
        note(s == 200 and b"application/ld+json" in corps, f"fiche recette {urlsplit(recette).path} ({s})")
        photo = re.search(rb'src="(/images/recipes/[^"]+)"', corps)
        if photo:
            s, h, _ = get(base + photo.group(1).decode())
            note(s == 200 and h.get("content-type", "").startswith("image/"), f"photo {photo.group(1).decode()} ({s})")
    ingredient = next((a.decode() for a in adresses if b"/ingredient/" in a), None)
    if ingredient:
        s, _, _ = get(base + urlsplit(ingredient).path)
        note(s == 200, f"fiche ingrédient {urlsplit(ingredient).path} ({s})")
    return erreurs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("base", help="adresse du site publié, ex. https://vegalim.pages.dev")
    ap.add_argument("--api-origin", required=True)
    a = ap.parse_args()
    erreurs = controler(a.base, a.api_origin.rstrip("/"))
    if erreurs:
        print(f"\n{len(erreurs)} problème(s) : le site publié n'est pas conforme.")
        sys.exit(1)
    print("\nSite publié conforme.")


if __name__ == "__main__":
    main()
