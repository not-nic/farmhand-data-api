"""
Shared field names copied from a parsed crop onto a Crop or MapCrop row.
"""

from typing import Any

CROP_VALUE_FIELDS = (
    "color",
    "yield_liters_per_sqm",
    "seed_liters_per_sqm",
    "needs_rolling",
    "root_crop",
    "planted_in",
    "harvested_in",
)

PRECISION_FARMING_FIELDS = ("nitrogen_targets", "yield_potential", "nitrogen_per_kg_ha")


def crop_values(source: Any, fields: tuple[str, ...] = CROP_VALUE_FIELDS) -> dict[str, Any]:
    """
    :param source: A FoliageCropModel, PrecisionFarmingCropModel, Crop or MapCrop.
    :param fields: Attribute names to copy.
    :return: Those attributes as a kwargs dict.
    """
    return {field: getattr(source, field) for field in fields}
