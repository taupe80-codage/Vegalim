"""propositions de prix : les corrections des membres passent par la modération

Revision ID: e2f3a4b5c6d7
Revises: d1e2f3a4b5c6
Create Date: 2026-11-28 02:00:00.000000

Idempotente : les bases créées par Base.metadata.create_all() ont déjà la table.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e2f3a4b5c6d7'
down_revision: Union[str, Sequence[str], None] = 'd1e2f3a4b5c6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if "price_proposals" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "price_proposals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("ingredient_key", sa.String(120), nullable=False),
        sa.Column("package_label", sa.String(120), nullable=False),
        sa.Column("old_price", sa.Float(), nullable=False),
        sa.Column("new_price", sa.Float(), nullable=False),
        sa.Column("user_email", sa.String(254), sa.ForeignKey("users.email", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="submitted"),
        sa.Column("moderator_email", sa.String(254), nullable=True),
        sa.Column("moderator_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_price_proposals_status", "price_proposals", ["status"])


def downgrade() -> None:
    op.drop_index("ix_price_proposals_status", table_name="price_proposals")
    op.drop_table("price_proposals")
