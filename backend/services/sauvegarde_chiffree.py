"""
sauvegarde_chiffree.py — Sauvegarde complète, chiffrée sur le serveur (2026-12-05).

Avant, la tâche GitHub (.github/workflows/sauvegarde.yml) faisait le pg_dump et
récupérait les fichiers de l'API, puis chiffrait : la base et les photos
passaient EN CLAIR sur une machine de GitHub, qui n'a pas de contrat de
sous-traitance (RGPD art. 28) en offre gratuite (docs/rgpd/contrats/README.md).

Désormais tout est fait ici, chez alwaysdata :
    1. pg_dump de la base (texte SQL compressé : base.sql.gz) ;
    2. archive des fichiers écrits par l'API (fichiers.tar.gz, sauvegarde_fichiers.py) ;
    3. tar des deux, chiffré par gpg (AES-256, phrase BACKUP_PASSPHRASE) ;
    4. relecture : déchiffrement et comparaison avec ce qui a été chiffré.
GitHub ne reçoit que le fichier chiffré, et jamais la phrase secrète.

Le format ne change pas : la restauration de docs/MISE_EN_LIGNE.md reste valable
(gpg --decrypt … | tar -xf - → base.sql.gz et fichiers.tar.gz).

Outils nécessaires sur le serveur : pg_dump (de version au moins égale à celle
du serveur PostgreSQL) et gpg. GET /admin/sauvegarde-chiffree/verifier dit
s'ils sont là, sans rien sauvegarder.
"""
from __future__ import annotations

import gzip
import hashlib
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

from backend.services import sauvegarde_fichiers

PHRASE_ENV = "BACKUP_PASSPHRASE"
# Tables dont l'absence signale un dump incomplet (même contrôle que l'ancienne tâche GitHub).
TABLES_ATTENDUES = ("public.users", "public.alembic_version")
LONGUEUR_MIN_PHRASE = 20
_EN_COURS = threading.Lock()


class SauvegardeImpossible(RuntimeError):
    """Configuration ou outil manquant, ou contrôle échoué : message lisible."""


class SauvegardeEnCours(RuntimeError):
    """Une sauvegarde chiffrée est déjà en cours."""


@dataclass
class Resultat:
    chemin: Path
    dossier: Path
    sha256: str
    tables: int
    fichiers: int
    octets_base: int
    infos: dict = field(default_factory=dict)


# ── Outils ────────────────────────────────────────────────────────────────────

def _version_majeure(texte: str) -> int | None:
    m = re.search(r"(\d+)(?:\.\d+)?", texte or "")
    return int(m.group(1)) if m else None


def trouver_pg_dump() -> str | None:
    """PG_DUMP s'il est donné, sinon le plus récent de /usr/lib/postgresql/*/bin,
    sinon celui du PATH. pg_dump doit être au moins de la version du serveur."""
    if os.getenv("PG_DUMP"):
        return os.environ["PG_DUMP"]
    candidats = sorted(Path("/usr/lib/postgresql").glob("*/bin/pg_dump"),
                       key=lambda p: _version_majeure(p.parent.parent.name) or 0)
    if candidats:
        return str(candidats[-1])
    return shutil.which("pg_dump")


def trouver_gpg() -> str | None:
    return os.getenv("GPG") or shutil.which("gpg")


def _version(outil: str | None) -> str | None:
    if not outil:
        return None
    try:
        out = subprocess.run([outil, "--version"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return (out.stdout or "").splitlines()[0].strip() if out.returncode == 0 and out.stdout else None


def version_serveur() -> int | None:
    """Version majeure du serveur PostgreSQL (None hors PostgreSQL)."""
    from backend.db.session import DATABASE_URL
    if not DATABASE_URL.startswith("postgresql"):
        return None
    from sqlalchemy import text
    from backend.db.session import engine
    with engine.connect() as cx:
        num = cx.execute(text("SHOW server_version_num")).scalar()
    return int(num) // 10000


def etat() -> dict:
    """Ce qu'il faut pour sauvegarder, sans rien sauvegarder."""
    from backend.db.session import DATABASE_URL
    pg_dump, gpg = trouver_pg_dump(), trouver_gpg()
    v_pg = _version(pg_dump)
    try:
        v_serveur = version_serveur()
    except Exception as e:  # base injoignable
        v_serveur, erreur_base = None, type(e).__name__
    else:
        erreur_base = None
    phrase = os.getenv(PHRASE_ENV, "")
    pret_pg = bool(v_pg) and (v_serveur is None or (_version_majeure(v_pg) or 0) >= v_serveur)
    return {
        "base_postgresql": DATABASE_URL.startswith("postgresql"),
        "version_serveur": v_serveur,
        "erreur_base": erreur_base,
        "pg_dump": pg_dump, "pg_dump_version": v_pg, "pg_dump_assez_recent": pret_pg,
        "gpg": gpg, "gpg_version": _version(gpg),
        "phrase_configuree": len(phrase) >= LONGUEUR_MIN_PHRASE,
        "pret": (DATABASE_URL.startswith("postgresql") and pret_pg and bool(_version(gpg))
                 and len(phrase) >= LONGUEUR_MIN_PHRASE and erreur_base is None),
    }


# ── Étapes ────────────────────────────────────────────────────────────────────

def _env_pg(url: str) -> dict:
    """Connexion par variables d'environnement : le mot de passe n'apparaît pas
    dans la liste des processus (il y serait avec l'URL en argument)."""
    from sqlalchemy.engine import make_url
    u = make_url(url)
    env = {**os.environ, "PGHOST": u.host or "", "PGPORT": str(u.port or 5432),
           "PGUSER": u.username or "", "PGDATABASE": u.database or "",
           "PGCONNECT_TIMEOUT": "20"}
    if u.password:
        env["PGPASSWORD"] = u.password
    return env


def dump_base(dest: Path) -> None:
    """pg_dump en SQL texte compressé (gzip niveau 9), comme l'ancienne tâche GitHub."""
    from backend.db.session import DATABASE_URL
    pg_dump = trouver_pg_dump()
    if not pg_dump:
        raise SauvegardeImpossible("pg_dump introuvable sur le serveur (variable PG_DUMP pour le désigner).")
    v_pg, v_serveur = _version_majeure(_version(pg_dump) or ""), version_serveur()
    if v_serveur and (v_pg or 0) < v_serveur:
        raise SauvegardeImpossible(
            f"pg_dump {v_pg} plus ancien que le serveur PostgreSQL {v_serveur} : "
            "désigner un pg_dump récent avec la variable PG_DUMP.")
    with open(dest, "wb") as out:
        proc = subprocess.run(
            [pg_dump, "--no-owner", "--no-acl", "--format=plain", "--compress=9"],
            stdout=out, stderr=subprocess.PIPE, env=_env_pg(DATABASE_URL), timeout=1200)
    if proc.returncode != 0:
        msg = proc.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or ["?"]
        raise SauvegardeImpossible(f"pg_dump a échoué (code {proc.returncode}) : {msg[0][:300]}")


def controler_dump(chemin: Path) -> int:
    """Vérifie que le dump est un gzip complet et contient les tables attendues.
    Renvoie le nombre de tables."""
    tables: set[str] = set()
    try:
        with gzip.open(chemin, "rt", encoding="utf-8", errors="replace") as f:
            for ligne in f:
                if ligne.startswith("CREATE TABLE "):
                    tables.add(ligne.split()[2])
    except (OSError, EOFError) as e:
        raise SauvegardeImpossible(f"Dump illisible ou tronqué : {e}") from e
    manquantes = [t for t in TABLES_ATTENDUES if t not in tables]
    if manquantes:
        raise SauvegardeImpossible(f"Table(s) absente(s) du dump : {', '.join(manquantes)}.")
    return len(tables)


def _sha256(chemin: Path) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def _gpg(gpg: str, phrase: Path, *args: str) -> list[str]:
    # Phrase dans un fichier (droits 600) plutôt qu'en argument : invisible dans
    # la liste des processus.
    return [gpg, "--batch", "--yes", "--quiet", "--no-tty", "--pinentry-mode", "loopback",
            "--passphrase-file", str(phrase), *args]


def chiffrer(membres: dict[str, Path], sortie: Path, phrase_fichier: Path) -> None:
    """tar (non compressé) des membres, chiffré par gpg en AES-256."""
    gpg = trouver_gpg()
    if not gpg:
        raise SauvegardeImpossible("gpg introuvable sur le serveur (variable GPG pour le désigner).")
    tar_path = sortie.with_suffix(".tar")
    with tarfile.open(tar_path, "w") as tar:
        for nom, chemin in membres.items():
            tar.add(chemin, arcname=nom)
    try:
        proc = subprocess.run(
            _gpg(gpg, phrase_fichier, "--symmetric", "--cipher-algo", "AES256",
                 "--compress-algo", "none", "--output", str(sortie), str(tar_path)),
            capture_output=True, timeout=1200)
    finally:
        tar_path.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise SauvegardeImpossible(
            f"gpg n'a pas chiffré (code {proc.returncode}) : "
            f"{proc.stderr.decode('utf-8', 'replace').strip()[:300]}")


def relire(chiffre: Path, phrase_fichier: Path, attendus: dict[str, str]) -> None:
    """Une sauvegarde qu'on ne sait pas relire ne sert à rien : on la déchiffre
    et on compare chaque membre (SHA-256) à ce qui a été chiffré."""
    gpg = trouver_gpg()
    proc = subprocess.Popen(_gpg(gpg, phrase_fichier, "--decrypt", str(chiffre)),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    vus: dict[str, str] = {}
    try:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as tar:
            for m in tar:
                f = tar.extractfile(m)
                if f is None:
                    continue
                h = hashlib.sha256()
                for bloc in iter(lambda: f.read(1 << 20), b""):
                    h.update(bloc)
                vus[m.name] = h.hexdigest()
    except tarfile.TarError as e:
        proc.kill()
        raise SauvegardeImpossible(f"La sauvegarde chiffrée ne se relit pas : {e}") from e
    finally:
        proc.stdout.close()
        err = proc.stderr.read()
        proc.stderr.close()
        code = proc.wait(timeout=120)
    if code != 0:
        raise SauvegardeImpossible(
            f"Déchiffrement de contrôle impossible (code {code}) : {err.decode('utf-8', 'replace')[:300]}")
    if vus != attendus:
        raise SauvegardeImpossible("La sauvegarde chiffrée ne correspond pas à ce qui a été chiffré.")


# ── Ensemble ──────────────────────────────────────────────────────────────────

def creer(dossier_parent: Path | None = None) -> Resultat:
    """Fabrique la sauvegarde chiffrée dans un dossier temporaire. L'appelant
    supprime `Resultat.dossier` (avec shutil.rmtree) une fois le fichier envoyé.
    Rien n'y reste en clair : le dump et l'archive sont effacés dès le chiffrement."""
    phrase = os.getenv(PHRASE_ENV, "")
    if len(phrase) < LONGUEUR_MIN_PHRASE:
        raise SauvegardeImpossible(
            f"{PHRASE_ENV} absente ou trop courte dans l'environnement du serveur "
            f"(au moins {LONGUEUR_MIN_PHRASE} caractères).")
    if not _EN_COURS.acquire(blocking=False):
        raise SauvegardeEnCours()
    dossier = Path(tempfile.mkdtemp(prefix="vegalim-sauvegarde-",
                                    dir=str(dossier_parent) if dossier_parent else None))
    try:
        os.chmod(dossier, 0o700)
        phrase_fichier = dossier / "phrase"
        fd = os.open(phrase_fichier, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(phrase)

        base = dossier / "base.sql.gz"
        dump_base(base)
        tables = controler_dump(base)

        try:
            archive, resume = sauvegarde_fichiers.creer_archive(dossier=dossier)
        except sauvegarde_fichiers.SauvegardeEnCours as e:
            raise SauvegardeEnCours() from e
        fichiers = dossier / "fichiers.tar.gz"
        archive.replace(fichiers)

        membres = {"base.sql.gz": base, "fichiers.tar.gz": fichiers}
        attendus = {nom: _sha256(p) for nom, p in membres.items()}
        octets_base = base.stat().st_size

        sortie = dossier / "sauvegarde.tar.gpg"
        try:
            chiffrer(membres, sortie, phrase_fichier)
        finally:
            for p in membres.values():          # plus rien en clair sur le disque
                p.unlink(missing_ok=True)
        try:
            relire(sortie, phrase_fichier, attendus)
        finally:
            phrase_fichier.unlink(missing_ok=True)

        return Resultat(chemin=sortie, dossier=dossier, sha256=_sha256(sortie), tables=tables,
                        fichiers=resume["fichiers"], octets_base=octets_base,
                        infos={"absents": resume["absents"], "cree_le": resume["cree_le"]})
    except BaseException:
        shutil.rmtree(dossier, ignore_errors=True)
        raise
    finally:
        _EN_COURS.release()
