"""
Pydantic model for the result of a crop catalogue ingest.
"""

from pydantic import BaseModel


class CropIngestResult(BaseModel):
    """
    Summary of a crop catalogue ingest.

    Attributes:
        crops_upserted: Number of crops created or updated.
        xml_failures: Number of foliage XML files that failed to parse and were skipped.
        missing_prices: Fruit types with no matching fillType economy data.
        game_version: The game version the bundle was dumped from, if its manifest says.
    """

    crops_upserted: int = 0
    xml_failures: int = 0
    missing_prices: list[str] = []
    game_version: str | None = None
