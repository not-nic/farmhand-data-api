"""add_soil_types

Adds farmland soil types and the maps.xml soil map path.

Revision ID: d261a5d9aa33
Revises: 9d042b4ac21b
Create Date: 2026-11-29 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd261a5d9aa33'
down_revision: Union[str, None] = '9d042b4ac21b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('map_farmlands', sa.Column('soil_types', sa.JSON(none_as_null=True), nullable=True))
    op.add_column('map_information', sa.Column('soil_map_path', sa.String(length=255), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('map_information', 'soil_map_path')
    op.drop_column('map_farmlands', 'soil_types')
