"""add_map_crops

Add the map_crops table, storing each map's crops resolved from its own
foliage, fill type and Precision Farming XML against the crop catalogue.

Revision ID: 9c7e2a4f1b08
Revises: 760462656fe3
Create Date: 2026-12-06 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9c7e2a4f1b08"
down_revision: Union[str, None] = "760462656fe3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "map_crops",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("map_id", sa.Integer(), nullable=False),
        sa.Column("crop_id", sa.UUID(), nullable=True),
        sa.Column("origin", sa.String(length=10), nullable=False),
        sa.Column("fruit_type", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("config_path", sa.String(length=255), nullable=False),
        sa.Column("color", sa.String(length=7), nullable=True),
        sa.Column("yield_liters_per_sqm", sa.Float(), nullable=False),
        sa.Column("seed_liters_per_sqm", sa.Float(), nullable=False),
        sa.Column("price_per_liter", sa.Float(), nullable=True),
        sa.Column("needs_rolling", sa.Boolean(), nullable=False),
        sa.Column("root_crop", sa.Boolean(), nullable=False),
        sa.Column("planted_in", sa.JSON(), nullable=False),
        sa.Column("harvested_in", sa.JSON(), nullable=False),
        sa.Column("nitrogen_targets", sa.JSON(), nullable=True),
        sa.Column("yield_potential", sa.JSON(), nullable=True),
        sa.Column("nitrogen_per_kg_ha", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["crop_id"], ["crops.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["map_id"], ["maps.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("map_id", "fruit_type"),
    )
    op.create_index(op.f("ix_map_crops_map_id"), "map_crops", ["map_id"], unique=False)
    op.create_index(op.f("ix_map_crops_fruit_type"), "map_crops", ["fruit_type"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_map_crops_fruit_type"), table_name="map_crops")
    op.drop_index(op.f("ix_map_crops_map_id"), table_name="map_crops")
    op.drop_table("map_crops")
