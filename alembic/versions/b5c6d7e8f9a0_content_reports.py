"""Signalements de recettes et de photos (règlement sur les services numériques)

Revision ID: b5c6d7e8f9a0
Revises: a4b5c6d7e8f9
Create Date: 2026-12-04 03:00:00.000000

Table content_reports : signalement d'une recette ou de sa photo par un membre,
et décision motivée de la modération. Idempotente : les bases créées par
Base.metadata.create_all() ont déjà la table.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b5c6d7e8f9a0'
down_revision: Union[str, Sequence[str], None] = 'a4b5c6d7e8f9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if "content_reports" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "content_reports",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("recipe_id", sa.String(100), nullable=False),
        sa.Column("reason", sa.String(30), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
        sa.Column("user_email", sa.String(254), sa.ForeignKey("users.email", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("decision", sa.String(20), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_content_reports_recipe_id", "content_reports", ["recipe_id"])
    op.create_index("ix_content_reports_user_email", "content_reports", ["user_email"])


def downgrade() -> None:
    if "content_reports" in sa.inspect(op.get_bind()).get_table_names():
        op.drop_table("content_reports")
