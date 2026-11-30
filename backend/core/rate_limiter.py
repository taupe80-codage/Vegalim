"""
rate_limiter.py — Rate limiting IP-based, Redis-aware.

Modes :
  1. Redis (recommandé en production multi-process)
     Activé si REDIS_URL est défini dans l'environnement.
     Clé Redis : "rl:{route}|{ip}:{window_start}" avec TTL = 2 × window_seconds.

  2. Mémoire (développement / serveur mono-process)
     Fallback automatique si Redis est indisponible.
     ⚠️  Inefficace avec plusieurs workers Uvicorn (limite ×N workers).

Usage dans les routes :
    check_rate_limit(request, limit=60, window_seconds=60)
    → lève HTTP 429 si l'IP dépasse la limite dans la fenêtre.

Un compteur par route (méthode + chemin générique, ex. « GET /recettes/{recipe_id} ») :
chaque route a sa propre limite, et parcourir le catalogue ne doit pas consommer
les 5 inscriptions / 10 min de /auth/register (ce qui arrivait avec un seul
compteur par IP pour toutes les routes).

Configuration .env :
    REDIS_URL=redis://localhost:6379/0
    RATE_LIMIT_TRUSTED_HOPS=0   # voir client_ip() ci-dessous

Adresse du client derrière un relais (revue de sécurité 2026-11-27, même
mécanisme que Sciencaroma) : derrière Caddy, alwaysdata ou un CDN,
request.client.host est l'adresse du RELAIS. Tous les visiteurs partageaient
alors un seul compteur : un seul abuseur bloquait la connexion de tout le monde.
À l'inverse, croire le premier X-Forwarded-For venu laisse chacun choisir
l'adresse qu'il veut et contourner la limite. RATE_LIMIT_TRUSTED_HOPS = N
retient la N-ième entrée de X-Forwarded-For en partant de la DROITE, c'est-à-dire
celle posée par le N-ième relais de confiance — la seule qu'un client ne puisse
pas fabriquer. 0 (défaut) : on ignore l'en-tête. Valeur à MESURER sur
l'hébergement (champ xff= du journal des 429), jamais à deviner :
    derrière le Caddy du docker-compose (qui réécrit l'en-tête) : 1
"""
import ipaddress
import logging
import math
import os
import time
from collections import defaultdict

from fastapi import HTTPException, Request, status

logger = logging.getLogger(__name__)

# ── Backend Redis ─────────────────────────────────────────────────────────────

_redis_client = None
_redis_init_done = False


def _get_redis():
    """Retourne le client Redis ou None si indisponible."""
    global _redis_client, _redis_init_done
    if _redis_init_done:
        return _redis_client
    _redis_init_done = True
    url = os.getenv("REDIS_URL")
    if not url:
        logger.debug("REDIS_URL absent — rate limiter en mémoire (dev)")
        return None
    try:
        import redis
        _redis_client = redis.from_url(url, socket_connect_timeout=1, decode_responses=True)
        _redis_client.ping()
        logger.info("Rate limiter Redis connecté : %s", url.split("@")[-1])
        return _redis_client
    except ImportError:
        logger.warning(
            "redis-py non installé (pip install redis). "
            "Rate limiter en mémoire — inefficace en multi-process."
        )
    except Exception as e:
        logger.warning("Redis inaccessible (%s) — fallback mémoire.", e)
    return None


def _check_redis(bucket: str, limit: int, window_seconds: int) -> None:
    """Rate limiting via Redis (sliding window par fenêtre fixe)."""
    r = _get_redis()
    window_start = math.floor(time.time() / window_seconds)
    key = f"rl:{bucket}:{window_start}"
    count = r.incr(key)
    if count == 1:
        r.expire(key, window_seconds * 2)  # TTL 2× pour chevaucher les fenêtres
    if count > limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Limite dépassée. Réessayez dans {window_seconds} secondes.",
            headers={"Retry-After": str(window_seconds)},
        )


# ── Backend mémoire (fallback) ────────────────────────────────────────────────

_store: dict[str, list[float]] = defaultdict(list)


def _check_memory(bucket: str, limit: int, window_seconds: int) -> None:
    """Rate limiting en mémoire (sliding window)."""
    now = time.monotonic()
    _store[bucket] = [t for t in _store[bucket] if now - t < window_seconds]
    if len(_store[bucket]) >= limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Trop de tentatives. Réessayez dans {window_seconds} secondes.",
            headers={"Retry-After": str(window_seconds)},
        )
    _store[bucket].append(now)


# ── Adresse du client ─────────────────────────────────────────────────────────

def _trusted_hops() -> int:
    try:
        return max(0, int(os.getenv("RATE_LIMIT_TRUSTED_HOPS", "0").strip() or 0))
    except ValueError:
        logger.warning("RATE_LIMIT_TRUSTED_HOPS illisible — en-tête X-Forwarded-For ignoré")
        return 0


def forwarded_chain(request: Request) -> list[str]:
    """Entrées de X-Forwarded-For, de la plus ancienne (gauche) à la plus récente (droite)."""
    xff = request.headers.get("x-forwarded-for") or ""
    return [p.strip() for p in xff.split(",") if p.strip()]


def client_ip(request: Request) -> str:
    """Adresse retenue pour la limitation (voir l'en-tête du module)."""
    hops = _trusted_hops()
    parts = forwarded_chain(request)
    if hops and parts:
        # Chaîne plus courte que prévu : la DERNIÈRE entrée, jamais la plus à
        # gauche (celle que le client écrit lui-même).
        chosen = parts[-hops] if len(parts) >= hops else parts[-1]
        try:
            return str(ipaddress.ip_address(chosen))
        except ValueError:
            pass
    return request.client.host if request.client else "unknown"


# ── API publique ──────────────────────────────────────────────────────────────

def check_rate_limit(request: Request, limit: int, window_seconds: int,
                     email: str | None = None) -> None:
    """
    Vérifie la limite de requêtes par email (prioritaire) ou par IP.

    - Si `email` fourni : clé = email (plus juste derrière un proxy)
    - Sinon : clé = IP du client
    Le compteur est propre à la route appelée (voir l'en-tête du module).

    Utilise Redis si REDIS_URL est défini, sinon mémoire.
    Lève HTTP 429 si la limite est atteinte.
    """
    # Clé de rate limiting : email > IP
    ip = client_ip(request)
    identifier = email if email else ip
    bucket = f"{route_scope(request)}|{identifier}"
    r = _get_redis()
    try:
        if r is not None:
            _check_redis(bucket, limit, window_seconds)
        else:
            _check_memory(bucket, limit, window_seconds)
    except HTTPException:
        # xff= : de quoi mesurer RATE_LIMIT_TRUSTED_HOPS sur l'hébergement réel
        logger.warning("ratelimit.exceeded route=%s ip=%s xff=%s peer=%s",
                       route_scope(request), ip, request.headers.get("x-forwarded-for", "-"),
                       request.client.host if request.client else "-")
        raise


def route_scope(request: Request) -> str:
    """« GET /recettes/{recipe_id} » : méthode + chemin générique de la route (un
    seul compteur pour toutes les fiches), sinon le chemin brut."""
    route = request.scope.get("route")
    path = getattr(route, "path", None) or request.url.path
    return f"{request.method} {path}"
