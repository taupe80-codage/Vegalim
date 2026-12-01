"""allergies chiffrées : user_profiles.allergies passe de JSON à texte chiffré

Revision ID: d1e2f3a4b5c6
Revises: c0d1e2f3a4b5
Create Date: 2026-11-28 00:30:00.000000

Une allergie est une donnée de santé pour la CNIL : elle est désormais soumise
au consentement santé et chiffrée comme cycle_phase et health_goal
(core/encryption.EncryptedJSON). Les valeurs déjà enregistrées, en clair,
restent lisibles et sont chiffrées à la prochaine écriture du profil.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd1e2f3a4b5c6'
down_revision: Union[str, Sequence[str], None] = 'c0d1e2f3a4b5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("user_profiles") as batch:
        batch.alter_column("allergies", existing_type=sa.JSON(), type_=sa.Text(),
                           existing_nullable=True, postgresql_using="allergies::text")


def downgrade() -> None:
    # Les valeurs chiffrées ne sont pas du JSON : on les vide plutôt que de
    # casser la conversion (le consentement santé reste à redonner).
    op.execute("UPDATE user_profiles SET allergies = NULL WHERE allergies IS NOT NULL AND allergies NOT LIKE '[%'")
    with op.batch_alter_table("user_profiles") as batch:
        batch.alter_column("allergies", existing_type=sa.Text(), type_=sa.JSON(),
                           existing_nullable=True, postgresql_using="allergies::json")
