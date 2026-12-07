"""
Pydantic model for a crop's Precision Farming nitrogen fields.
"""

from pydantic import BaseModel


class PrecisionFarmingCropModel(BaseModel):
    """
    A crop's nitrogen fields, derived from its PrecisionFarming.xml fruitRequirement.

    Attributes:
        nitrogen_targets: Nitrogen target per soil type, or None.
        yield_potential: Yield potential per soil type, or None.
        nitrogen_per_kg_ha: Nitrogen target on loam soil, or None.
    """

    nitrogen_targets: dict[str, float] | None = None
    yield_potential: dict[str, float] | None = None
    nitrogen_per_kg_ha: float | None = None
