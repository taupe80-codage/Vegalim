"""
backend/core/security_headers.py — Middleware HTTP security headers.

Ajoute les headers de sécurité standard sur toutes les réponses.
Distingue les routes frontend (React SPA) des routes API pures (JSON).

Headers posés :
  X-Frame-Options           → interdit l'embedding dans une iframe
  X-Content-Type-Options    → interdit le MIME-sniffing
  Referrer-Policy           → limite les infos envoyées au site tiers
  Permissions-Policy        → désactive les APIs navigateur inutilisées
  Content-Security-Policy   → restreint les sources de contenu autorisées

Note HSTS :
  Strict-Transport-Security : posé par le Caddyfile dans le docker-compose. Depuis
  le 2026-11-27, posé aussi ici, mais seulement en production ET sur une requête
  arrivée en HTTPS (hébergement sans Caddy, comme alwaysdata) : jamais en
  développement HTTP, où il provoquerait des boucles.

Usage :
    from backend.core.security_headers import SecurityHeadersMiddleware
    app.add_middleware(SecurityHeadersMiddleware)
"""
import os
from starlette.middleware.base import BaseHTTPMiddleware

# ── Content-Security-Policy ───────────────────────────────────────────────────

# Routes frontend React (SPA Vite) :
#   script-src 'self'          → seuls les scripts du même domaine (Vite génère des fichiers hashés)
#   style-src 'unsafe-inline'  → nécessaire si composants React utilisent style={{ }} inline
#   img-src data:              → certaines images sont encodées en base64
#   connect-src 'self'         → appels API vers la même origine
#   worker-src blob:           → Web Workers éventuels (Vite HMR en dev)
#   challenges.cloudflare.com  → widget anti-robot Turnstile du formulaire
#                                d'inscription (script + iframe), comme Sciencaroma
_TURNSTILE = "https://challenges.cloudflare.com"
_CSP_FRONTEND = (
    "default-src 'self'; "
    f"script-src 'self' {_TURNSTILE}; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https:; "
    "font-src 'self' data:; "
    f"connect-src 'self' {_TURNSTILE}; "
    f"frame-src {_TURNSTILE}; "
    "worker-src blob:; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self';"
)

# Routes API pures (JSON) : rien de permis sauf les appels explicites
_CSP_API = "default-src 'none'; frame-ancestors 'none';"

# Préfixes identifiant une route frontend
_FRONTEND_PATHS = ("/ui", "/assets", "/static", "/favicon",
                   # pages HTML indexables (backend/api/routes/seo.py) ;
                   # « /recette/ » avec la barre : ne couvre pas l'API /recettes
                   "/idees", "/recette/", "/images")


def _hsts_enabled() -> bool:
    from backend.core.config import settings
    return settings.is_production


def _is_frontend(path: str) -> bool:
    # Fiches ingrédients indexables (/ingredient, /ingredient/<slug>) : sans
    # elles, elles recevaient la CSP de l'API (« default-src 'none' ») et leur
    # feuille de style était bloquée (constaté le 2026-11-27). Test exact :
    # l'API /ingredients/… (au pluriel) garde la CSP stricte.
    if path == "/ingredient" or path.startswith("/ingredient/"):
        return True
    return path in ("/", "/health", "/healthz") or any(
        path.startswith(p) for p in _FRONTEND_PATHS
    )


# ── Middleware ────────────────────────────────────────────────────────────────

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Injecte les security headers sur toutes les réponses."""

    async def dispatch(self, request, call_next):
        response = await call_next(request)

        # Headers universels
        response.headers["X-Frame-Options"]        = "DENY"
        response.headers["X-Content-Type-Options"]  = "nosniff"
        response.headers["Referrer-Policy"]         = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"]      = (
            "geolocation=(), microphone=(), camera=(), "
            "payment=(), usb=(), interest-cohort=()"
        )

        # CSP adapté au type de route
        response.headers["Content-Security-Policy"] = (
            _CSP_FRONTEND if _is_frontend(request.url.path) else _CSP_API
        )

        # HSTS : posé par le Caddyfile dans le docker-compose, mais sur un
        # hébergement sans Caddy (alwaysdata) personne ne le posait. Seulement en
        # production et sur une requête arrivée en HTTPS (directe ou via le relais).
        # HSTS_TOUJOURS=1 : pour un relais qui force HTTPS sans transmettre
        # X-Forwarded-Proto (option « Force HTTPS » d'alwaysdata, comportement du
        # relais non documenté) — tout le trafic y est alors en HTTPS.
        if _hsts_enabled() and "strict-transport-security" not in response.headers and (
                os.getenv("HSTS_TOUJOURS", "").strip() == "1"
                or request.url.scheme == "https"
                or request.headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"):
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        return response
