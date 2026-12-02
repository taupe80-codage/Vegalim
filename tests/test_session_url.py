"""Pilote PostgreSQL fixé dans l'URL de la base (passage à SQLAlchemy 2.1).

SQLAlchemy 2.1 associe « postgresql:// » à psycopg 3, absent des dépendances :
l'API ne démarrait plus. L'URL doit donc nommer psycopg2 explicitement.
"""

import pytest
from sqlalchemy.engine import make_url

from backend.db import session


@pytest.mark.parametrize(
    "brute, attendue",
    [
        ("postgresql://u:p@h:5432/alim_db", "postgresql+psycopg2://u:p@h:5432/alim_db"),
        # Déjà explicite : on ne touche à rien
        ("postgresql+psycopg2://u:p@h/alim_db", "postgresql+psycopg2://u:p@h/alim_db"),
        ("postgresql+asyncpg://u:p@h/alim_db", "postgresql+asyncpg://u:p@h/alim_db"),
        ("sqlite:///alim_dev.db", "sqlite:///alim_dev.db"),
    ],
)
def test_pin_driver(brute, attendue):
    assert session._pin_driver(brute) == attendue


def test_url_heroku_postgres_devient_psycopg2(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@h:5432/alim_db")
    url = session._build_url()
    assert url == "postgresql+psycopg2://u:p@h:5432/alim_db"
    assert make_url(url).get_driver_name() == "psycopg2"


def test_url_par_parametres_separes(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_USER", "u")
    monkeypatch.setenv("DB_PASSWORD", "p")
    monkeypatch.setenv("DB_HOST", "h")
    assert make_url(session._build_url()).get_driver_name() == "psycopg2"
