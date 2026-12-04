"""
tests/test_profile_export.py — Droit d'accès : l'export contient les données elles-mêmes.

Avant le 2026-12-04, l'historique n'était exporté que sous forme de compteurs,
et les photos, corrections d'ingrédients et versions de recettes manquaient.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone

from tests.test_reviews import env, USERS  # noqa: F401  (fixture partagée)


def test_export_contient_compte_historique_et_contributions(env, monkeypatch):  # noqa: F811
    c, who, Session = env
    from backend.db.models import PriceProposal, RecipeHistory, User
    with Session() as db:
        u = db.get(User, USERS[0])
        u.terms_version = "2026-12-04"
        u.terms_accepted_at = datetime.now(timezone.utc)
        db.add(RecipeHistory(user_email=USERS[0], recipe_id="r1", action="view"))
        db.add(PriceProposal(id="p1", ingredient_key="tofu", package_label="400 g",
                             old_price=2.5, new_price=2.9, user_email=USERS[0]))
        db.commit()

    @contextmanager
    def _session():
        db = Session()
        try:
            yield db
            db.commit()
        finally:
            db.close()

    import backend.db.session as session_mod
    import backend.api.routes.profile as profile_routes
    monkeypatch.setattr(session_mod, "db_session", _session)
    monkeypatch.setattr(profile_routes, "get_profile", lambda email: {})

    who["email"] = USERS[0]
    data = c.get("/profil/export").json()
    assert data["account"]["terms_version"] == "2026-12-04"
    assert data["history"] == [{"recipe_id": "r1", "action": "view",
                                "created_at": data["history"][0]["created_at"]}]
    for key in ("photos", "ingredient_corrections", "recipe_versions", "contributions", "reviews"):
        assert key in data
    assert [p["new_price"] for p in data["price_proposals"]] == [2.9]
    assert "alim-platform.com" not in str(data)
