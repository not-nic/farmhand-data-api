"""
Pydantic response model for crops.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict

from src.api.constants import SeedRateLevel
from src.api.core.schema.crops.precision_farming import SeedRateModel


class CropResponse(BaseModel):
    """
    A Pydantic model of a crop database object.
    """

    id: UUID
    fruit_type: str
    name: str
    color: str | None = None
    yield_liters_per_sqm: float
    seed_liters_per_sqm: float
    price_per_liter: float | None = None
    needs_rolling: bool
    root_crop: bool
    planted_in: list[str]
    harvested_in: list[str]
    nitrogen_targets: dict[str, float] | None = None
    yield_potential: dict[str, float] | None = None
    nitrogen_per_kg_ha: float | None = None
    seed_rates: dict[SeedRateLevel, SeedRateModel] | None = None
    default_crop: bool

    model_config = ConfigDict(from_attributes=True)
