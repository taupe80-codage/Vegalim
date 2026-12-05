"""
rate_limiter.py — Rate limiting IP-based, Redis-aware.

Modes :
  1. Redis (recommandé en production multi-process)
     Activé si REDIS_URL est défini dans l'environnement.
     Clé Redis : "rl:{route}|{ip}:{window_start}" avec TTL = window_seconds.

  2. Mémoire (développement / serveur mono-process)
     Fallback automatique si Redis est indisponible.
     ⚠️  Inefficace avec plusieurs workers Uvicorn (limite ×N workers).
     C'est le mode de la production (alwaysdata, un seul processus, sans Redis).

Durée de conservation des adresses IP (politique de confidentialité : « une
heure au plus, puis oubliée ») : la plus longue fenêtre est d'une heure. En
mémoire, un compteur est supprimé dès que sa fenêtre est passée depuis la
dernière requête (_balayer, au plus une fois par minute) ; avant le 2026-12-05,
une adresse qui ne revenait pas restait jusqu'au redémarrage. En Redis, la clé
expire à la fin de sa fenêtre.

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

Relais qui n'envoie PAS X-Forwarded-For (constaté chez alwaysdata le
2026-12-04 : xff=- peer=::1) : RATE_LIMIT_IP_HEADER = nom de l'en-tête qu'il
pose (x-real-ip, forwarded…), lu dans le champ cand= du journal des 429.
On en prend la dernière valeur. Ne le régler que si le relais écrase cet
en-tête : sinon chaque client choisirait son adresse.
"""
import ipaddress
import logging
import math
import os
import threading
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
        # Fenêtre fixe : la clé ne sert plus après window_start + window_seconds.
        r.expire(key, window_seconds)
    if count > limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Limite dépassée. Réessayez dans {window_seconds} secondes.",
            headers={"Retry-After": str(window_seconds)},
        )


# ── Backend mémoire (fallback) ────────────────────────────────────────────────

_store: dict[str, list[float]] = defaultdict(list)
_fenetres: dict[str, int] = {}          # compteur → durée de sa fenêtre (s)
_verrou = threading.Lock()              # routes synchrones : plusieurs threads
_dernier_balayage = 0.0
BALAYAGE_SECONDES = 60


def _balayer(now: float) -> None:
    """Oublie les compteurs (donc les adresses IP) dont la fenêtre est passée
    depuis leur dernière requête. Appelé sous _verrou."""
    global _dernier_balayage
    if now - _dernier_balayage < BALAYAGE_SECONDES:
        return
    _dernier_balayage = now
    for bucket in list(_store):
        horodatages = _store[bucket]
        if not horodatages or now - horodatages[-1] >= _fenetres.get(bucket, 0):
            del _store[bucket]
            _fenetres.pop(bucket, None)


def _check_memory(bucket: str, limit: int, window_seconds: int) -> None:
    """Rate limiting en mémoire (sliding window)."""
    now = time.monotonic()
    with _verrou:
        _balayer(now)
        _fenetres[bucket] = max(_fenetres.get(bucket, 0), window_seconds)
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


def _ip_header() -> str:
    return os.getenv("RATE_LIMIT_IP_HEADER", "").strip().lower()


def _clean_ip(value: str) -> str | None:
    """« 1.2.3.4 », « [2001:db8::1]:443 », « "1.2.3.4:5678" » → adresse lisible, sinon None."""
    v = value.strip().strip('"')
    if v.startswith("["):
        v = v[1:v.find("]")] if "]" in v else v[1:]
    elif v.count(":") == 1:                       # IPv4:port
        v = v.split(":", 1)[0]
    try:
        return str(ipaddress.ip_address(v))
    except ValueError:
        return None


def header_ip(request: Request, name: str) -> str | None:
    """Adresse posée par le relais dans un en-tête à valeur unique (X-Real-IP…)
    ou dans Forwarded (RFC 7239, dernier « for= »). Comme pour X-Forwarded-For,
    on prend la DERNIÈRE valeur : celle du relais, pas celle du client."""
    raw = request.headers.get(name) or ""
    if not raw:
        return None
    if name == "forwarded":
        fors = [p.split("=", 1)[1] for el in raw.split(",") for p in el.split(";")
                if p.strip().lower().startswith("for=")]
        return _clean_ip(fors[-1]) if fors else None
    return _clean_ip(raw.split(",")[-1])


def client_ip(request: Request) -> str:
    """Adresse retenue pour la limitation (voir l'en-tête du module).
    RATE_LIMIT_IP_HEADER passe AVANT X-Forwarded-For : chez alwaysdata, le relais
    écrase X-Real-IP mais transmet tel quel un X-Forwarded-For fabriqué par le
    client (mesuré le 2026-12-04) ; un TRUSTED_HOPS oublié ne doit pas l'emporter."""
    name = _ip_header()
    if name:
        ip = header_ip(request, name)
        if ip:
            return ip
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


# En-têtes qu'un relais utilise d'ordinaire pour l'adresse du visiteur : leurs
# valeurs vont dans la ligne « ratelimit.exceeded » pour savoir lequel régler.
_IP_HEADERS = ("x-real-ip", "forwarded", "x-client-ip", "true-client-ip",
               "cf-connecting-ip", "x-forwarded-host", "x-forwarded-proto", "via")


def _proxy_diagnostic(request: Request) -> str:
    found = [f"{h}={request.headers[h][:120]}" for h in _IP_HEADERS if h in request.headers]
    names = ",".join(sorted({k.lower() for k in request.headers.keys()}))
    return f"cand=[{' | '.join(found) or '-'}] hdrs={names}"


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
        # xff=, cand=, hdrs= : de quoi régler RATE_LIMIT_TRUSTED_HOPS ou
        # RATE_LIMIT_IP_HEADER sur l'hébergement réel (noms d'en-têtes seulement,
        # valeurs des seuls en-têtes de relais : pas de cookie ni de jeton).
        logger.warning("ratelimit.exceeded route=%s ip=%s xff=%s peer=%s %s",
                       route_scope(request), ip, request.headers.get("x-forwarded-for", "-"),
                       request.client.host if request.client else "-",
                       _proxy_diagnostic(request))
        raise


def route_scope(request: Request) -> str:
    """« GET /recettes/{recipe_id} » : méthode + chemin générique de la route (un
    seul compteur pour toutes les fiches), sinon le chemin brut."""
    route = request.scope.get("route")
    path = getattr(route, "path", None) or request.url.path
    return f"{request.method} {path}"
