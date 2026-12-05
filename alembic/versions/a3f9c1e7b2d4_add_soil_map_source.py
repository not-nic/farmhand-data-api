"""add_soil_map_source

Adds where each map's soil types came from, and clears every farmland's soil
types so they're recomputed with the generic fallback, the soil type mask and a
recorded source.

Revision ID: a3f9c1e7b2d4
Revises: d261a5d9aa33
Create Date: 2026-12-05 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a3f9c1e7b2d4'
down_revision: Union[str, None] = 'd261a5d9aa33'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('map_information', sa.Column('soil_map_source', sa.String(length=20), nullable=True))
    op.execute("UPDATE map_farmlands SET soil_types = NULL")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('map_information', 'soil_map_source')
