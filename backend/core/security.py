"""
Hachage et vérification des mots de passe — argon2id (comme Sciencaroma).

Jusqu'au 2026-11-27 : bcrypt via passlib, bibliothèque qui n'est plus maintenue
(et qui imposait bcrypt < 5). Les empreintes bcrypt existantes restent
vérifiables (bibliothèque bcrypt directement) et sont remplacées par une empreinte
argon2id à la connexion suivante (needs_rehash, cf. user_service.authenticate).

Profil argon2id recommandé par l'OWASP (m = 19 Mio, t = 2, p = 1) plutôt que le
défaut d'argon2-cffi (64 Mio) : l'hébergement n'a que 256 Mo. Un seul calcul à
la fois par processus, pour que des connexions simultanées ne s'additionnent pas.
"""
import secrets
import threading

import bcrypt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
_slot = threading.BoundedSemaphore(1)
_BCRYPT_PREFIXES = ("$2a$", "$2b$", "$2y$")


def hash_password(password: str) -> str:
    with _slot:
        return _hasher.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    if not hashed:
        return False
    if hashed.startswith(_BCRYPT_PREFIXES):
        # Empreinte d'avant argon2. passlib tronquait à 72 octets sans erreur
        # (truncate_error=False) : même règle, sinon ces mots de passe longs
        # ne passeraient plus.
        try:
            return bcrypt.checkpw(plain.encode("utf-8")[:72], hashed.encode("utf-8"))
        except ValueError:
            return False
    try:
        with _slot:
            return _hasher.verify(hashed, plain)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


_empreinte_leurre: str | None = None


def verifier_a_blanc(plain: str) -> None:
    """Même calcul qu'une vraie vérification, pour une adresse sans compte.

    Sans lui, la connexion répond en quelques millisecondes pour une adresse
    inconnue et en plusieurs dizaines pour un compte existant : la durée
    révélerait qui est inscrit (2026-12-01). L'empreinte leurre est calculée
    une fois, au premier besoin."""
    global _empreinte_leurre
    if _empreinte_leurre is None:
        _empreinte_leurre = hash_password(secrets.token_urlsafe(16))
    verify_password(plain, _empreinte_leurre)


def needs_rehash(hashed: str) -> bool:
    """Vrai pour une empreinte bcrypt ou des paramètres argon2 dépassés."""
    if not hashed or hashed.startswith(_BCRYPT_PREFIXES):
        return True
    try:
        return _hasher.check_needs_rehash(hashed)
    except InvalidHashError:
        return True
