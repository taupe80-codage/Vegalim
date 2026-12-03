"""user_profiles.allergies retirée : donnée de santé jamais lue par l'appli

Revision ID: d1e2f3a4b5c6
Revises: c5d6e7f8a9b1
Create Date: 2026-12-04 01:00:00.000000

Relecture juridique du 2026-12-03 : les allergies sont des données de santé
(RGPD art. 9). L'interface ne les envoyait pas et aucun code ne les lisait ;
plutôt que de les chiffrer, on cesse de les collecter et on efface la colonne
(minimisation, art. 5-1-c). Les filtres d'allergènes restent des filtres de
recherche, jamais enregistrés.

Idempotente : sans effet si la colonne n'existe plus.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd1e2f3a4b5c6'
down_revision: Union[str, Sequence[str], None] = 'c5d6e7f8a9b1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    existing = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("user_profiles")}
    if "allergies" in existing:
        with op.batch_alter_table("user_profiles") as batch:
            batch.drop_column("allergies")


def downgrade() -> None:
    with op.batch_alter_table("user_profiles") as batch:
        batch.add_column(sa.Column("allergies", sa.JSON(), nullable=True))
