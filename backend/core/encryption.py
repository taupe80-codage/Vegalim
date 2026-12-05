"""
encryption.py — Chiffrement des données de santé sensibles (Art. 9 RGPD).

Utilise Fernet (AES-128-CBC + HMAC-SHA256) via la bibliothèque `cryptography`.

Colonnes concernées dans UserProfile :
  - cycle_phase  (phase du cycle menstruel)
  - health_goal  (objectif santé : anémie, diabète…)

Configuration :
  Variable d'environnement HEALTH_DATA_KEY (Fernet key en base64-urlsafe).
  Générer : python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

Changement de clé (2026-12-05, services/cle_sante.py) :
  HEALTH_DATA_KEY peut contenir plusieurs clés séparées par des virgules,
  « nouvelle,ancienne ». La PREMIÈRE chiffre ; toutes savent déchiffrer
  (MultiFernet). Au démarrage, l'API rechiffre avec la première clé tout ce qui
  est encore sous une ancienne ; on retire ensuite l'ancienne de la variable.
  Marche à suivre : docs/MISE_EN_LIGNE.md, « Changer la clé des données de santé ».

Mode dégradé :
  Si HEALTH_DATA_KEY est absent (développement), données stockées en clair
  avec avertissement. Ne jamais déployer sans cette clé.
"""
import logging
import os

logger = logging.getLogger(__name__)

_fernet = None      # MultiFernet : chiffre avec la 1re clé, déchiffre avec toutes
_fernets: list = []  # les mêmes clés, une par une (pour savoir laquelle a servi)
_warned = False


def cles_configurees() -> list[str]:
    """Clés de HEALTH_DATA_KEY, la clé actuelle d'abord. Ne jamais les journaliser."""
    raw = os.getenv("HEALTH_DATA_KEY") or ""
    return [k.strip() for k in raw.split(",") if k.strip()]


def _get_fernet():
    global _fernet, _fernets, _warned
    if _fernet is not None:
        return _fernet
    cles = cles_configurees()
    if not cles:
        if not _warned:
            logger.warning(
                "HEALTH_DATA_KEY non défini — données santé stockées en clair. "
                "Non conforme RGPD Art. 9 en production."
            )
            _warned = True
        return None
    try:
        from cryptography.fernet import Fernet, MultiFernet
        fernets = [Fernet(k.encode()) for k in cles]
        _fernet, _fernets = MultiFernet(fernets), fernets
        return _fernet
    except Exception as e:
        # Le message de cryptography ne contient pas la clé.
        logger.error("Erreur initialisation Fernet : %s", e)
        return None


def fernets_par_cle() -> list:
    """Un Fernet par clé configurée, dans l'ordre de HEALTH_DATA_KEY."""
    return list(_fernets) if _get_fernet() is not None else []


def ressemble_a_un_jeton(value) -> bool:
    """Jeton Fernet : « gAAAAA… » (octet de version 0x80 + horodatage), au moins
    100 caractères. Sert à ne pas confondre une valeur chiffrée avec une clé
    inconnue et une ancienne valeur enregistrée en clair."""
    return isinstance(value, str) and value.startswith("gAAAAA") and len(value) >= 100


def encrypt_health(value: str | None) -> str | None:
    """Chiffre une valeur de santé. Mode dégradé si pas de clé."""
    if value is None:
        return None
    f = _get_fernet()
    if f is None:
        return value
    return f.encrypt(value.encode()).decode()


def decrypt_health(value: str | None) -> str | None:
    """Déchiffre une valeur de santé. Tolérance texte clair pour migration."""
    if value is None:
        return None
    f = _get_fernet()
    if f is None:
        return value
    try:
        return f.decrypt(value.encode()).decode()
    except Exception:
        if ressemble_a_un_jeton(value):
            # Chiffrée avec une clé qui n'est plus dans HEALTH_DATA_KEY (ancienne
            # clé retirée trop tôt) : ne pas afficher le jeton comme une valeur.
            # La base n'est pas modifiée : remettre la clé suffit à la relire.
            logger.error("decrypt_health : donnée chiffrée avec une clé absente de HEALTH_DATA_KEY")
            return None
        logger.debug("decrypt_health : erreur ignorée (repli)", exc_info=False)
        return value  # Valeur stockée en clair (migration)


# ── TypeDecorator SQLAlchemy (import lazy) ────────────────────────────────────

def EncryptedString(length: int = 255):
    """
    Factory qui retourne un TypeDecorator SQLAlchemy pour chiffrement transparent.

    Import de SQLAlchemy différé pour ne pas bloquer les tests sans SQLAlchemy.

    Usage dans models.py :
        from backend.core.encryption import EncryptedString
        cycle_phase = Column(EncryptedString(120), nullable=True)
    """
    from sqlalchemy import String
    from sqlalchemy.types import TypeDecorator

    class _EncryptedString(TypeDecorator):
        impl     = String
        cache_ok = True

        def process_bind_param(self, value, dialect):
            return encrypt_health(value)

        def process_result_value(self, value, dialect):
            return decrypt_health(value)

    return _EncryptedString(length)


def EncryptedJSON():
    """
    Comme EncryptedString, pour une valeur JSON (liste d'allergies…) : sérialisée
    puis chiffrée, stockée en texte. Tolère à la lecture les valeurs enregistrées
    en clair avant le chiffrement (re-chiffrées à la prochaine écriture).
    Allergies chiffrées depuis le 2026-11-27 (données de santé, RGPD art. 9).
    """
    import json
    from sqlalchemy import Text
    from sqlalchemy.types import TypeDecorator

    class _EncryptedJSON(TypeDecorator):
        impl     = Text
        cache_ok = True

        def process_bind_param(self, value, dialect):
            if value is None:
                return None
            return encrypt_health(json.dumps(value, ensure_ascii=False))

        def process_result_value(self, value, dialect):
            if value is None:
                return None
            if not isinstance(value, str):          # déjà décodé par le pilote (ancienne colonne JSON)
                return value
            try:
                return json.loads(decrypt_health(value))
            except (ValueError, TypeError):
                logger.warning("EncryptedJSON : valeur illisible ignorée")
                return None

    return _EncryptedJSON()
