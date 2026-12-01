"""vérification de l'adresse : users.email_verified_at + jetons de confirmation

Revision ID: b9c0d1e2f3a4
Revises: a8b9c0d1e2f3
Create Date: 2026-11-27 20:00:00.000000

Une adresse non vérifiée ne donne plus ni la modération ni les contributions
publiques (recettes, photos, avis, corrections, prix). Les comptes existants
restent non vérifiés : il leur suffit de redemander un lien depuis l'appli
(ou de réinitialiser leur mot de passe, ce qui prouve aussi l'accès à la boîte).

Idempotente : les bases créées par Base.metadata.create_all() ont déjà la
colonne et la table.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b9c0d1e2f3a4'
down_revision: Union[str, Sequence[str], None] = 'a8b9c0d1e2f3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "email_verified_at" not in {c["name"] for c in insp.get_columns("users")}:
        op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))
    if "email_verification_tokens" not in insp.get_table_names():
        op.create_table(
            "email_verification_tokens",
            sa.Column("token_hash", sa.String(64), primary_key=True),
            sa.Column("email", sa.String(254),
                      sa.ForeignKey("users.email", ondelete="CASCADE"), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_email_verification_tokens_email", "email_verification_tokens", ["email"])


def downgrade() -> None:
    op.drop_index("ix_email_verification_tokens_email", table_name="email_verification_tokens")
    op.drop_table("email_verification_tokens")
    op.drop_column("users", "email_verified_at")
