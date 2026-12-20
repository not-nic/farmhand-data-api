"""
Pydantic models for a parsed farmlands.xml file.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_serializer

Polygon = list[list[int]]


class FarmlandXmlEntryModel(BaseModel):
    """
    A single <farmland> entry from farmlands.xml.
    """

    farmland_number: int
    price_scale: float = 1.0
    default: bool = False


class FarmlandsXmlModel(BaseModel):
    """
    Parsed representation of a map's farmlands.xml file.
    """

    price_per_ha: float | None = None
    farmlands: list[FarmlandXmlEntryModel] = Field(default_factory=list)


class SoilZones(BaseModel):
    """
    The polygons covering each soil type within a farmland, keyed like its soil types.
    """

    loamy_sand: list[Polygon] | None = None
    sandy_loam: list[Polygon] | None = None
    loam: list[Polygon] | None = None
    silty_clay: list[Polygon] | None = None

    @model_serializer(mode="wrap")
    def _drop_unset_soils(self, handler: Any) -> dict[str, Any]:
        """
        Leave soils with no zones out of the dump, so the stored shape stays stable.

        :param handler: (Any) Pydantic's default serializer.
        :return: (dict[str, Any]) The dump without unset soils.
        """
        return {soil: zones for soil, zones in handler(self).items() if zones is not None}


class FarmlandResponse(BaseModel):
    """
    Pydantic response model for a single farmland.
    """

    number: int
    price_per_ha: float | None = None
    price_scale: float | None = None
    default: bool = False
    size_ha: float | None = None
    coordinates: list | None = None
    soil_types: dict[str, float] | None = None
    area_types: dict[str, float] | None = None
    soil_zones: SoilZones | None = None

    model_config = ConfigDict(from_attributes=True)


class FarmlandRescaleRequest(BaseModel):
    """
    Pydantic Model for a Farmland rescale request.
    """

    offset_x: float
    offset_y: float
    scale_x: float = Field(default=1.0, gt=0)
    scale_y: float = Field(default=1.0, gt=0)
