"""recompute_base_game_soil_types

Re-parses maps whose soil types came from the Precision Farming mod's copy of a
base game soil map, or from the generic soil map, so their soil map layer is
registered against the base game's own soil maps and their soil types recomputed.

Moving a parsed map back to EXTRACTED makes the scheduler re-run its XML
handlers, which register the soil map layer. Clearing soil types queues the
soil map builder.

Revision ID: b7e2d4f8a1c3
Revises: a3f9c1e7b2d4
Create Date: 2026-12-05 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'b7e2d4f8a1c3'
down_revision: Union[str, None] = 'a3f9c1e7b2d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

AFFECTED_MAP_IDS = """
    SELECT map_id FROM map_information
    WHERE soil_map_source IN ('BASE_GAME', 'GENERIC') OR soil_map_path LIKE '$data/maps/%'
"""


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        f"""
        UPDATE maps SET ingestion_status = 'EXTRACTED', ingestion_error = NULL
        WHERE ingestion_status IN ('PARSED', 'COMPLETE')
          AND id IN ({AFFECTED_MAP_IDS})
        """
    )
    op.execute(
        f"""
        UPDATE map_farmlands SET soil_types = NULL
        WHERE map_id IN ({AFFECTED_MAP_IDS})
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
