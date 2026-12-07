"""add_crops

Add the crop catalogue table, ingested from a crop bundle in the resources bucket.

Revision ID: 760462656fe3
Revises: b7e2d4f8a1c3
Create Date: 2026-12-06 00:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "760462656fe3"
down_revision: Union[str, None] = "b7e2d4f8a1c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "crops",
        sa.Column("id", sa.UUID(), nullable=False),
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
        sa.Column("default_crop", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_crops_fruit_type"), "crops", ["fruit_type"], unique=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_crops_fruit_type"), table_name="crops")
    op.drop_table("crops")
