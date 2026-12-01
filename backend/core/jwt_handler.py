"""
Création et vérification des tokens JWT.
La variable d'environnement SECRET_KEY est OBLIGATOIRE en production.
En développement, une clé aléatoire est générée à chaque démarrage (tokens
non persistants entre redémarrages — comportement attendu en dev).

Bibliothèque : PyJWT (comme Sciencaroma). python-jose 3.5.0 avait une faille
sans correctif et dépendait d'ecdsa, faillible lui aussi (revue de sécurité
2026-11-27). Les jetons HS256 déjà émis restent valides : même format.
"""
import os
import secrets
from datetime import datetime, timedelta, timezone
import jwt
from jwt import PyJWTError

# Charger .env avant de lire SECRET_KEY
# (jwt_handler est importe avant load_dotenv dans main.py)
try:
    from dotenv import load_dotenv as _load_dotenv
    _load_dotenv()
except ImportError:
    pass  # python-dotenv non installe — ok en prod avec variable systeme

_raw = os.getenv("SECRET_KEY")
if not _raw:
    import warnings
    import secrets as _secrets
    _raw = _secrets.token_urlsafe(64)
    warnings.warn(
        "SECRET_KEY non definie — cle aleatoire generee. "
        "Les tokens JWT ne survivront pas aux redemarrages. "
        "Definissez SECRET_KEY en variable d'environnement pour la production.",
        stacklevel=1,
    )

SECRET = _raw
ALGO   = "HS256"


def create_token(data: dict) -> str:
    # Durée lue depuis config (JWT_EXPIRE_MINUTES, défaut 1440 = 24h)
    # Import local pour éviter les imports circulaires au chargement du module
    from backend.core.config import settings
    payload = data.copy()
    payload["exp"] = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    return jwt.encode(payload, SECRET, algorithm=ALGO)


def verify_token(token: str) -> dict | None:
    """Claims du jeton, ou None s'il est expiré, falsifié, sans date
    d'expiration, ou signé avec un autre algorithme que HS256."""
    try:
        return jwt.decode(token, SECRET, algorithms=[ALGO], options={"require": ["exp"]})
    except (PyJWTError, TypeError, ValueError):
        return None
