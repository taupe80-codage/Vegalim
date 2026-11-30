"""inactivité des comptes : users.last_login_at + users.inactivity_warned_at

Revision ID: c0d1e2f3a4b5
Revises: b9c0d1e2f3a4
Create Date: 2026-11-27 23:00:00.000000

Durée de conservation annoncée dans la politique de confidentialité : sans
connexion pendant 3 ans, avertissement par e-mail, puis suppression 30 jours
plus tard (services/account_retention.py). Les comptes existants n'ont pas
d'historique de connexion : leur date de création fait foi.

Idempotente : les bases créées par Base.metadata.create_all() ont déjà les colonnes.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c0d1e2f3a4b5'
down_revision: Union[str, Sequence[str], None] = 'b9c0d1e2f3a4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLONNES = ("last_login_at", "inactivity_warned_at")


def upgrade() -> None:
    existantes = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("users")}
    for nom in _COLONNES:
        if nom not in existantes:
            op.add_column("users", sa.Column(nom, sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    for nom in reversed(_COLONNES):
        op.drop_column("users", nom)
