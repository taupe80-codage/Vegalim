"""
Logger centralisé — ALIM_PROJECT_UNIFIED.

Usage dans n'importe quel module :
    from backend.core.logger import get_logger
    logger = get_logger(__name__)
    logger.info("Recettes chargées : %d", len(recipes))
    logger.warning("Fichier manquant : %s", path)
    logger.error("Crash chargement JSON : %s", e)

Format : [LEVEL] [module] message
Niveau par défaut : INFO (configurable via variable d'environnement LOG_LEVEL).
"""
import hashlib
import logging
import os
import re
import sys

# ── Configuration globale ─────────────────────────────────────────────────────
_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

# Force UTF-8 sur Windows (console cp1252 incompatible avec les caractères Unicode)
_stdout = sys.stdout
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        _stdout = sys.stdout
    except Exception:
        pass

logging.basicConfig(
    level   = getattr(logging, _LEVEL, logging.INFO),
    format  = "[%(levelname)s] [%(name)s] %(message)s",
    stream  = _stdout,
    force   = True,
)

# Réduire le bruit des bibliothèques tierces
for noisy in ("uvicorn.access",):
    logging.getLogger(noisy).setLevel(logging.WARNING)


# ── Adresses e-mail masquées dans les journaux (RGPD : minimisation) ──────────
# Les journaux de l'hébergeur sont gardés selon ses durées à lui : ils ne
# reçoivent plus d'adresse, seulement un pseudonyme stable (« e-mail:3f9a1c2b »)
# qui permet encore de suivre un même compte d'une ligne à l'autre. Le
# pseudonyme dépend de SECRET_KEY : il ne se recalcule pas sans elle.
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def pseudonymize_email(email: str) -> str:
    key = os.getenv("SECRET_KEY", "")
    digest = hashlib.sha256(f"{key}|{email.strip().lower()}".encode()).hexdigest()[:8]
    return f"e-mail:{digest}"


def mask_emails(text: str) -> str:
    return _EMAIL_RE.sub(lambda m: pseudonymize_email(m.group(0)), text)


class EmailMaskFilter(logging.Filter):
    """Remplace les adresses e-mail du message (arguments compris) par un pseudonyme."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            return True
        if "@" in msg:
            record.msg, record.args = mask_emails(msg), None
        return True


def _install_email_mask() -> None:
    for handler in logging.getLogger().handlers:
        if not any(isinstance(f, EmailMaskFilter) for f in handler.filters):
            handler.addFilter(EmailMaskFilter())


_install_email_mask()


def get_logger(name: str) -> logging.Logger:
    """Retourne un logger nommé. Utiliser __name__ comme convention."""
    return logging.getLogger(name)

# ── Formatter JSON (production) ───────────────────────────────────────────────

class _JSONFormatter(logging.Formatter):
    """
    Formatter JSON pour les environnements de production.
    Activé via LOG_FORMAT=json dans les variables d'environnement.
    Compatible avec Datadog, CloudWatch, Loki, etc.
    """
    def format(self, record: logging.LogRecord) -> str:
        import json
        from datetime import datetime, timezone
        d = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level":     record.levelname,
            "module":    record.name,
            "message":   record.getMessage(),
        }
        if record.exc_info:
            d["exception"] = self.formatException(record.exc_info)
        if hasattr(record, "request_id"):
            d["request_id"] = record.request_id
        if hasattr(record, "duration_ms"):
            d["duration_ms"] = record.duration_ms
        return json.dumps(d, ensure_ascii=False)


def _configure_json_logging() -> None:
    """Active le formatter JSON sur le handler root."""
    root = logging.getLogger()
    fmt  = _JSONFormatter()
    for handler in root.handlers:
        handler.setFormatter(fmt)
    _install_email_mask()
    logging.getLogger(__name__).info("JSON logging activé")
