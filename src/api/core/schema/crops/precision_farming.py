"""
Pydantic models for a crop's Precision Farming nitrogen and seed rate fields.
"""

from pydantic import BaseModel, ConfigDict

from src.api.constants import SeedRateLevel, SoilType


class SeedRateModel(BaseModel):
    """
    One Precision Farming seed rate level for a crop.

    Attributes:
        seeds_per_sqm: Seeds per square metre.
        liters_per_sqm: Seed usage in litres per square metre.
        yield_potential: Yield multiplier at this rate, per soil type.
    """

    seeds_per_sqm: float
    liters_per_sqm: float
    yield_potential: dict[SoilType, float] = {}


class PrecisionFarmingCropModel(BaseModel):
    """
    A crop's Precision Farming fields, from PrecisionFarming.xml, a map.xml, or a
    catalogue Crop (via model_validate with from_attributes).

    Attributes:
        nitrogen_targets: Nitrogen target per soil type, or None.
        yield_potential: Yield potential per soil type, or None.
        nitrogen_per_kg_ha: Nitrogen target on loam soil, or None.
        seed_rates: Seed rates by level, or None.
    """

    nitrogen_targets: dict[SoilType, float] | None = None
    yield_potential: dict[SoilType, float] | None = None
    nitrogen_per_kg_ha: float | None = None
    seed_rates: dict[SeedRateLevel, SeedRateModel] | None = None

    model_config = ConfigDict(from_attributes=True)
