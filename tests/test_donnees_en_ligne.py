"""
tests/test_donnees_en_ligne.py — Décisions de la modération rejouées après une mise à jour du serveur (2026-11-30).

L'API réécrit en marche des fichiers suivis par git (prix, nutrition recalculée).
La base garde les décisions ; scripts/mettre_a_jour_serveur.sh remet les fichiers
à l'état du dépôt et met à jour, puis le démarrage de l'API les rejoue
(services/donnees_en_ligne.py).
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.db import session
from backend.db.models import IngredientCorrection, PriceProposal
from backend.services import donnees_en_ligne as dl
from tests.test_prix_moderation import MEMBRE, MOD, _prix, ctx  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[1]


def _paquets(raw, key):
    return [p["price"] for p in raw[key]["packages"]]


def _historique(c, who, key, label, prix):
    """Un membre propose ×1,5, la modération saisit ×1,2 puis accepte la proposition."""
    who["email"] = MEMBRE
    assert c.put(f"/planning/prices/{key}", json={"package_label": label, "new_price": round(prix * 1.5, 2)}).status_code == 202
    who["email"] = MOD
    assert c.put(f"/planning/prices/{key}", json={"package_label": label, "new_price": round(prix * 1.2, 2)}).status_code == 200
    pid = c.get("/planning/prices/moderation/queue").json()["results"][0]["id"]
    assert c.post(f"/planning/prices/moderation/{pid}/accept", json={}).status_code == 200


def test_prix_saisi_par_la_moderation_trace_en_base(ctx):
    c, who, catalogue, key, label, prix = ctx
    who["email"] = MOD
    nouveau = round(prix * 1.2, 2)
    assert c.put(f"/planning/prices/{key}", json={"package_label": label, "new_price": nouveau}).status_code == 200
    with session.SessionLocal() as db:
        p = db.query(PriceProposal).one()
        assert (p.status, p.old_price, p.new_price, p.moderator_email, p.user_email) == \
               ("accepted", prix, nouveau, MOD, MOD)
        assert p.reviewed_at is not None


def test_acceptation_garde_le_prix_reellement_remplace(ctx):
    c, who, catalogue, key, label, prix = ctx
    _historique(c, who, key, label, prix)
    with session.SessionLocal() as db:
        membre = db.query(PriceProposal).filter(PriceProposal.user_email == MEMBRE).one()
        assert membre.old_price == round(prix * 1.2, 2)      # et non le prix vu à la proposition
    assert _prix(catalogue, key, label) == round(prix * 1.5, 2)


def test_rejeu_sur_le_catalogue_du_depot_redonne_le_meme_etat(ctx):
    c, who, catalogue, key, label, prix = ctx
    depot = catalogue.read_text(encoding="utf-8")
    _historique(c, who, key, label, prix)
    apres = json.loads(catalogue.read_text(encoding="utf-8"))
    raw = json.loads(depot)                                   # git checkout du fichier
    with session.SessionLocal() as db:
        stats = dl.reappliquer_prix(db, raw)
    assert (stats["acceptes"], stats["rejoues"], stats["ignores"]) == (2, 2, [])
    assert _paquets(raw, key) == _paquets(apres, key)        # paquets mis à l'échelle compris


def test_le_depot_l_emporte_si_le_prix_a_change_depuis(ctx):
    c, who, catalogue, key, label, prix = ctx
    depot = json.loads(catalogue.read_text(encoding="utf-8"))
    who["email"] = MOD
    c.put(f"/planning/prices/{key}", json={"package_label": label, "new_price": round(prix * 1.2, 2)})
    amont = round(prix * 0.9, 2)                              # nouveau relevé de prix dans le dépôt
    next(p for p in depot[key]["packages"] if p["label"] == label)["price"] = amont
    with session.SessionLocal() as db:
        stats = dl.reappliquer_prix(db, depot)
    assert stats["rejoues"] == 0 and len(stats["ignores"]) == 1
    assert "prix changé dans le dépôt" in stats["ignores"][0]["raison"]
    assert next(p for p in depot[key]["packages"] if p["label"] == label)["price"] == amont


def test_paquet_disparu_du_depot(ctx):
    c, who, catalogue, key, label, prix = ctx
    depot = json.loads(catalogue.read_text(encoding="utf-8"))
    who["email"] = MOD
    c.put(f"/planning/prices/{key}", json={"package_label": label, "new_price": round(prix * 1.2, 2)})
    del depot[key]
    with session.SessionLocal() as db:
        stats = dl.reappliquer_prix(db, depot)
    assert stats["ignores"] == [{"ingredient": key, "paquet": label, "raison": "paquet absent du dépôt"}]


def test_rejeu_deja_applique_ne_change_rien(ctx):
    c, who, catalogue, key, label, prix = ctx
    who["email"] = MOD
    c.put(f"/planning/prices/{key}", json={"package_label": label, "new_price": round(prix * 1.2, 2)})
    raw = json.loads(catalogue.read_text(encoding="utf-8"))
    with session.SessionLocal() as db:
        stats = dl.reappliquer_prix(db, raw)
    assert (stats["rejoues"], stats["deja_au_prix"]) == (0, 1)


def _correction(db, iid, statut, champ="protein_g", jours=0):
    db.add(IngredientCorrection(id=str(uuid.uuid4()), ingredient_id=iid, ingredient_name=iid, field=champ,
                                proposed_value=1.0, source_ref="Ciqual", status=statut,
                                reviewed_at=datetime(2026, 11, 1, tzinfo=timezone.utc) + timedelta(days=jours)))


def _avec_depot(monkeypatch, texte):
    """Simule `git show HEAD:prices_catalog.json`."""
    monkeypatch.setattr(dl, "texte_du_depot", lambda rel: texte if rel == dl.CATALOGUE else None)


def test_rejouer_prix_part_du_depot_quel_que_soit_le_fichier(ctx, monkeypatch):
    c, who, catalogue, key, label, prix = ctx
    depot = catalogue.read_text(encoding="utf-8")
    _historique(c, who, key, label, prix)
    apres = json.loads(catalogue.read_text(encoding="utf-8"))
    _avec_depot(monkeypatch, depot)
    for etat in (depot, catalogue.read_text(encoding="utf-8")):   # remis à zéro, ou déjà rejoué
        catalogue.write_text(etat, encoding="utf-8")
        with session.SessionLocal() as db:
            stats = dl.rejouer_prix(db)
        assert stats["base"] == "dépôt" and stats["rejoues"] == 2
        assert _paquets(json.loads(catalogue.read_text(encoding="utf-8")), key) == _paquets(apres, key)
    with session.SessionLocal() as db:
        assert dl.rejouer_prix(db)["ecrit"] is False      # rien ne change : pas de réécriture


def test_rejeu_garde_la_date_de_la_decision(ctx, monkeypatch):
    c, who, catalogue, key, label, prix = ctx
    depot = catalogue.read_text(encoding="utf-8")
    who["email"] = MOD
    c.put(f"/planning/prices/{key}", json={"package_label": label, "new_price": round(prix * 1.2, 2)})
    with session.SessionLocal() as db:
        db.query(PriceProposal).update({"reviewed_at": datetime(2027, 3, 4, 10, 0, tzinfo=timezone.utc)})
        db.commit()
    _avec_depot(monkeypatch, depot)
    with session.SessionLocal() as db:
        dl.rejouer_prix(db)
    assert json.loads(catalogue.read_text(encoding="utf-8"))[key]["last_updated"] == "2027-03-04"


def test_sans_decision_le_fichier_revient_au_depot(ctx, monkeypatch):
    c, who, catalogue, key, label, prix = ctx
    depot = catalogue.read_text(encoding="utf-8")
    catalogue.write_text(depot + "\n", encoding="utf-8")    # fichier modifié hors décision
    _avec_depot(monkeypatch, depot)
    with session.SessionLocal() as db:
        stats = dl.rejouer_prix(db)
    assert stats["ecrit"] is True and catalogue.read_text(encoding="utf-8") == depot


def test_sans_git_le_rejeu_part_du_fichier(ctx, monkeypatch):
    c, who, catalogue, key, label, prix = ctx
    depot = catalogue.read_text(encoding="utf-8")
    who["email"] = MOD
    c.put(f"/planning/prices/{key}", json={"package_label": label, "new_price": round(prix * 1.2, 2)})
    catalogue.write_text(depot, encoding="utf-8")            # image Docker neuve : fichier d'origine
    monkeypatch.setattr(dl, "texte_du_depot", lambda rel: None)
    with session.SessionLocal() as db:
        stats = dl.rejouer_prix(db)
    assert stats["base"] == "fichier" and stats["rejoues"] == 1
    assert _prix(catalogue, key, label) == round(prix * 1.2, 2)


def test_reappliquer_relance_le_recalcul_des_ingredients_corriges(ctx, monkeypatch):
    import backend.api.routes.ingredient_corrections as ic
    from backend.services import nutrition_refresh
    c, who, catalogue, key, label, prix = ctx
    _avec_depot(monkeypatch, catalogue.read_text(encoding="utf-8"))
    with session.SessionLocal() as db:
        _correction(db, "lentille_corail", "accepted")
        _correction(db, "lentille_corail", "accepted", champ="iron_mg", jours=1)
        _correction(db, "tofu", "accepted")
        _correction(db, "pois_chiche", "rejected")
        _correction(db, "quinoa", "accepted", champ="other")  # remarque libre : pas de valeur
        db.commit()
    appels = {}
    monkeypatch.setattr(ic, "rebuild_file", lambda db: appels.setdefault("fichier", True))
    monkeypatch.setattr(nutrition_refresh, "refresh_for_ingredients",
                        lambda ids: appels.setdefault("ids", list(ids)) and
                        {"recipes": 3, "sub_recipes": 1, "nutrition_updated": 3, "seconds": 0.1})
    monkeypatch.setattr(dl, "comme_au_depot", lambda rels: True)      # juste après une mise à jour
    with session.SessionLocal() as db:
        res = dl.reappliquer(db)
    assert appels == {"fichier": True, "ids": ["lentille_corail", "tofu"]}
    assert res["ingredients_corriges"] == 2 and res["prix"]["ecrit"] is False
    assert res["etat_recalcul"] == "fait"

    # Redémarrage ordinaire : fichiers déjà recalculés en marche, pas de nouveau recalcul
    appels.clear()
    monkeypatch.setattr(dl, "comme_au_depot", lambda rels: False)
    with session.SessionLocal() as db:
        res = dl.reappliquer(db)
    assert appels == {"fichier": True} and res["etat_recalcul"] == "déjà fait" and res["recalcul"] is None


def test_rejeu_au_demarrage_seulement_en_production(monkeypatch):
    from backend.core.config import settings
    monkeypatch.delenv("REJEU_DECISIONS", raising=False)
    monkeypatch.setattr(type(settings), "is_production", property(lambda self: False))
    assert dl.actif() is False
    monkeypatch.setattr(type(settings), "is_production", property(lambda self: True))
    assert dl.actif() is True
    monkeypatch.setenv("REJEU_DECISIONS", "0")
    assert dl.actif() is False
    monkeypatch.setenv("REJEU_DECISIONS", "1")
    monkeypatch.setattr(type(settings), "is_production", property(lambda self: False))
    assert dl.actif() is True


def test_au_demarrage_n_empeche_jamais_l_api_de_demarrer(ctx, monkeypatch, caplog):
    monkeypatch.setenv("REJEU_DECISIONS", "1")
    monkeypatch.setattr(session, "DB_AVAILABLE", True)
    monkeypatch.setattr(dl, "reappliquer", lambda db: 1 / 0)
    assert dl.au_demarrage() is None
    assert "rejeu des décisions de la modération impossible" in caplog.text
    monkeypatch.setattr(session, "DB_AVAILABLE", False)
    assert dl.au_demarrage() is None
    monkeypatch.setenv("REJEU_DECISIONS", "0")
    monkeypatch.setattr(dl, "reappliquer", lambda db: (_ for _ in ()).throw(AssertionError("inactif")))
    assert dl.au_demarrage() is None


def test_au_demarrage_rejoue_et_journalise(ctx, monkeypatch, caplog):
    import logging
    c, who, catalogue, key, label, prix = ctx
    depot = catalogue.read_text(encoding="utf-8")
    who["email"] = MOD
    c.put(f"/planning/prices/{key}", json={"package_label": label, "new_price": round(prix * 1.2, 2)})
    catalogue.write_text(depot, encoding="utf-8")
    _avec_depot(monkeypatch, depot)
    monkeypatch.setenv("REJEU_DECISIONS", "1")
    monkeypatch.setattr(session, "DB_AVAILABLE", True)
    with caplog.at_level(logging.INFO, logger="backend.services.donnees_en_ligne"):
        res = dl.au_demarrage()
    assert res["prix"]["rejoues"] == 1 and _prix(catalogue, key, label) == round(prix * 1.2, 2)
    assert "donnees_en_ligne.reappliquer base=dépôt prix_rejoues=1/1" in caplog.text


def test_listes_du_script_shell_et_du_service_concordent():
    sh = (ROOT / "scripts" / "mettre_a_jour_serveur.sh").read_text(encoding="utf-8")
    bloc = re.search(r"^FICHIERS=\((.*?)^\)", sh, flags=re.S | re.M).group(1)
    assert tuple(bloc.split()) == dl.FICHIERS_REECRITS
    for f in dl.FICHIERS_REECRITS:
        assert (ROOT / f).is_file(), f


def test_texte_du_depot_sans_git(monkeypatch):
    import subprocess
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("git")))
    assert dl.texte_du_depot(dl.CATALOGUE) is None


def test_texte_du_depot_lit_le_commit_courant():
    texte = dl.texte_du_depot(dl.CATALOGUE)
    assert texte is not None and json.loads(texte)


def test_comme_au_depot_sur_le_vrai_depot():
    assert dl.comme_au_depot(("README.md",)) in (True, False)
    assert dl.comme_au_depot(dl.FICHIERS_REECRITS) is not None
