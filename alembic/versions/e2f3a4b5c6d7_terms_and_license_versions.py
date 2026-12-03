"""Versions acceptées : conditions d'utilisation (users) et licence des contributions

Revision ID: e2f3a4b5c6d7
Revises: d1e2f3a4b5c6
Create Date: 2026-12-04 02:00:00.000000

- users.terms_version / terms_accepted_at : version des conditions acceptées à
  l'inscription, et quand. Les comptes antérieurs restent à NULL (ils n'ont
  rien accepté : à leur faire accepter avant le lancement).
- recipe_submissions.license_version, photo_submissions.license_version :
  version de la licence accordée par l'auteur à l'envoi.

Idempotente : les bases créées par Base.metadata.create_all() ont déjà les colonnes.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e2f3a4b5c6d7'
down_revision: Union[str, Sequence[str], None] = 'd1e2f3a4b5c6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLUMNS = {
    "users": [
        ("terms_version", sa.String(20)),
        ("terms_accepted_at", sa.DateTime(timezone=True)),
    ],
    "recipe_submissions": [("license_version", sa.String(20))],
    "photo_submissions": [("license_version", sa.String(20))],
}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for table, cols in _COLUMNS.items():
        existing = {c["name"] for c in insp.get_columns(table)}
        missing = [(n, t) for n, t in cols if n not in existing]
        if missing:
            with op.batch_alter_table(table) as batch:
                for name, type_ in missing:
                    batch.add_column(sa.Column(name, type_, nullable=True))


def downgrade() -> None:
    for table, cols in _COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for name, _ in reversed(cols):
                batch.drop_column(name)
