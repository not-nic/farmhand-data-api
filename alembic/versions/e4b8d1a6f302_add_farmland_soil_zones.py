"""add_farmland_soil_zones

Add soil_zones to map_farmlands, storing the polygons covering each soil type.

Revision ID: e4b8d1a6f302
Revises: c2a7f491e8d6
Create Date: 2026-12-20 00:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e4b8d1a6f302"
down_revision: Union[str, None] = "c2a7f491e8d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "map_farmlands", sa.Column("soil_zones", sa.JSON(none_as_null=True), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("map_farmlands", "soil_zones")
