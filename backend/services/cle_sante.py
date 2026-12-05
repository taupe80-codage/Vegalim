"""
cle_sante.py — Changement de la clé des données de santé (HEALTH_DATA_KEY), 2026-12-05.

Les allergies, l'objectif santé et la phase du cycle sont chiffrés en base
(core/encryption.py). Si la clé fuit, ou par précaution, il faut pouvoir en
changer sans perdre ces données : tout déchiffrer avec l'ancienne clé et tout
rechiffrer avec la nouvelle.

La clé n'existe que dans l'environnement du site alwaysdata, pas dans le shell
SSH : le rechiffrement se fait donc dans l'API, au démarrage.

  1. HEALTH_DATA_KEY=« nouvelle,ancienne » puis redémarrer : la nouvelle clé
     chiffre, les deux déchiffrent ; au démarrage, rechiffrer() passe toutes les
     valeurs sous la nouvelle clé (et chiffre celles restées en clair).
  2. GET /admin/cle-sante : vérifier que plus rien n'est sous l'ancienne clé
     (« anciennes_cles » à 0) ni illisible.
  3. HEALTH_DATA_KEY=« nouvelle » puis redémarrer.

Une valeur qu'aucune clé ne déchiffre n'est jamais réécrite : remettre la bonne
clé dans la liste suffit à la récupérer. Les clés ne sont jamais journalisées
ni renvoyées par l'API.
"""
from __future__ import annotations

import json
import logging
import threading

import sqlalchemy as sa
from cryptography.fernet import InvalidToken

from backend.core import encryption

logger = logging.getLogger(__name__)

# Colonnes chiffrées de user_profiles (db/models.py), lues et écrites BRUTES :
# sans les TypeDecorator, pour voir le jeton et savoir quelle clé l'a produit.
COLONNES = ("allergies", "cycle_phase", "health_goal")
_TABLE = sa.table("user_profiles", sa.column("id"), *(sa.column(c) for c in COLONNES))

_EN_COURS = threading.Lock()


def _classer(valeur, fernets) -> tuple[str, int | None, str | None]:
    """(nature, rang de la clé, texte clair) d'une valeur brute.

    nature : « vide », « chiffree » (rang = clé qui la déchiffre), « clair »
    (valeur antérieure au chiffrement) ou « illisible » (jeton qu'aucune clé
    configurée ne déchiffre)."""
    if valeur is None or valeur == "":
        return "vide", None, None
    if not isinstance(valeur, str):              # ancienne colonne JSON décodée par le pilote
        return "clair", None, json.dumps(valeur, ensure_ascii=False)
    for rang, f in enumerate(fernets):
        try:
            return "chiffree", rang, f.decrypt(valeur.encode()).decode()
        except InvalidToken:
            continue
    if encryption.ressemble_a_un_jeton(valeur):
        return "illisible", None, None
    return "clair", None, valeur


def _bilan_vide(n_cles: int) -> dict:
    return {
        "cles": n_cles,                       # nombre de clés dans HEALTH_DATA_KEY
        "cle_actuelle": 0,                    # valeurs sous la 1re clé
        "anciennes_cles": 0,                  # valeurs sous une clé suivante
        "par_cle": [0] * n_cles,
        "en_clair": 0,
        "illisibles": 0,
        "vides": 0,
        "rechiffrees": 0,
    }


def rechiffrer(db, *, ecrire: bool = True) -> dict:
    """Passe sous la clé actuelle (1re de HEALTH_DATA_KEY) toute valeur chiffrée
    avec une ancienne clé ou restée en clair. ecrire=False : bilan seul.

    Renvoie des comptes, jamais de valeur ni de clé."""
    fernets = encryption.fernets_par_cle()
    bilan = _bilan_vide(len(fernets))
    if not fernets:
        bilan["erreur"] = "HEALTH_DATA_KEY absente ou invalide"
        return bilan
    actuelle = fernets[0]
    if not _EN_COURS.acquire(blocking=False):
        bilan["erreur"] = "Rechiffrement déjà en cours"
        return bilan
    try:
        lignes = db.execute(sa.select(_TABLE)).all()
        for ligne in lignes:
            changements = {}
            for col in COLONNES:
                nature, rang, clair = _classer(getattr(ligne, col), fernets)
                if nature == "vide":
                    bilan["vides"] += 1
                elif nature == "illisible":
                    bilan["illisibles"] += 1
                elif nature == "clair":
                    bilan["en_clair"] += 1
                    changements[col] = actuelle.encrypt(clair.encode()).decode()
                else:
                    bilan["par_cle"][rang] += 1
                    if rang == 0:
                        bilan["cle_actuelle"] += 1
                    else:
                        bilan["anciennes_cles"] += 1
                        changements[col] = actuelle.encrypt(clair.encode()).decode()
            if changements and ecrire:
                db.execute(sa.update(_TABLE).where(_TABLE.c.id == ligne.id).values(**changements))
                bilan["rechiffrees"] += len(changements)
        if ecrire:
            db.commit()
        return bilan
    except Exception:
        db.rollback()
        raise
    finally:
        _EN_COURS.release()


def etat(db) -> dict:
    """Bilan sans rien écrire : pour GET /admin/cle-sante."""
    bilan = rechiffrer(db, ecrire=False)
    bilan.pop("rechiffrees", None)
    bilan["peut_retirer_anciennes_cles"] = (
        bilan["cles"] > 1 and bilan["anciennes_cles"] == 0
        and bilan["illisibles"] == 0 and bilan["en_clair"] == 0 and "erreur" not in bilan
    )
    return bilan


def au_demarrage() -> None:
    """Appelé au démarrage de l'API. Ne bloque jamais le démarrage."""
    if not encryption.cles_configurees():
        return
    try:
        from backend.db.session import DB_AVAILABLE, SessionLocal
        if not DB_AVAILABLE:
            return
        db = SessionLocal()
        try:
            bilan = rechiffrer(db)
        finally:
            db.close()
    except Exception as e:
        logger.error("cle_sante.rechiffrement échoué : %s", type(e).__name__)
        return
    if bilan.get("erreur"):
        logger.error("cle_sante.rechiffrement impossible : %s", bilan["erreur"])
        return
    niveau = logging.ERROR if bilan["illisibles"] else logging.INFO
    logger.log(niveau, "cle_sante.rechiffrement cles=%s rechiffrees=%s actuelle=%s illisibles=%s",
               bilan["cles"], bilan["rechiffrees"], bilan["cle_actuelle"] + bilan["rechiffrees"],
               bilan["illisibles"])
