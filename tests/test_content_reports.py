"""
tests/test_content_reports.py — Signaler une recette ou une photo (DSA art. 16 et 17).

Parcours : signalement par un membre (accusé de réception), un seul ouvert par
contenu, liste de la modération, décision motivée notifiée, suppression du
compte (le signalement reste sans l'adresse), purge un an après la décision.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import backend.api.routes.content_reports as cr
from backend.core.data_io import load_catalogue_recipes
from tests.test_reviews import env, USERS, MOD  # noqa: F401  (fixture partagée)

RID = str(load_catalogue_recipes()[0]["id"])
BODY = {"kind": "photo", "recipe_id": RID, "reason": "wrong",
        "details": "La photo montre un autre plat que la recette."}


def test_signaler_puis_decider(env, monkeypatch):  # noqa: F811
    c, who, Session = env
    from backend.db.models import ContentReport, Notification
    monkeypatch.setattr(cr, "check_rate_limit", lambda *a, **k: None)
    who["email"] = USERS[0]

    assert c.post("/signalements", json={**BODY, "details": "court"}).status_code == 422
    assert c.post("/signalements", json={**BODY, "recipe_id": "inconnue"}).status_code == 404
    res = c.post("/signalements", json=BODY)
    assert res.status_code == 201, res.text
    rid = res.json()["id"]
    assert c.post("/signalements", json=BODY).status_code == 409      # déjà ouvert

    with Session() as db:   # accusé de réception
        assert db.query(Notification).filter(Notification.user_email == USERS[0],
                                             Notification.kind == "report.received").count() == 1

    assert c.get("/signalements/moderation").status_code == 403        # pas modérateur
    who["email"] = MOD
    data = c.get("/signalements/moderation").json()
    assert data["counts"]["open"] == 1 and data["results"][0]["user_email"] == USERS[0]

    assert c.post(f"/signalements/moderation/{rid}/decide",
                  json={"decision": "removed", "note": "x"}).status_code == 422   # raison obligatoire
    res = c.post(f"/signalements/moderation/{rid}/decide",
                 json={"decision": "removed", "note": "Photo retirée : c'était un autre plat."})
    assert res.status_code == 200 and res.json()["status"] == "closed"
    assert c.post(f"/signalements/moderation/{rid}/decide",
                  json={"decision": "kept", "note": "Encore ?"}).status_code == 409

    with Session() as db:   # la décision et sa raison parviennent à la personne
        n = db.query(Notification).filter(Notification.user_email == USERS[0],
                                          Notification.kind == "report.removed").one()
        assert "autre plat" in n.body

    # suppression du compte : le signalement reste, sans l'adresse
    with Session() as db:
        cr.anonymize_user_reports(db, USERS[0])
        db.commit()
        assert db.get(ContentReport, rid).user_email is None

    # purge un an après la décision
    from backend.services.retention import purge_expired_data
    with Session() as db:
        db.get(ContentReport, rid).decided_at = datetime.now(timezone.utc) - timedelta(days=400)
        db.commit()
        assert purge_expired_data(db)["content_reports"] == 1
