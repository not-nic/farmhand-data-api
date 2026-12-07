"""add_crop_seed_rates

Add seed_rates to crops and map_crops, storing Precision Farming seed rates
(low/medium/high) per fruit type.

Revision ID: c2a7f491e8d6
Revises: 9c7e2a4f1b08
Create Date: 2026-12-07 00:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c2a7f491e8d6"
down_revision: Union[str, None] = "9c7e2a4f1b08"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("crops", sa.Column("seed_rates", sa.JSON(), nullable=True))
    op.add_column("map_crops", sa.Column("seed_rates", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("map_crops", "seed_rates")
    op.drop_column("crops", "seed_rates")
