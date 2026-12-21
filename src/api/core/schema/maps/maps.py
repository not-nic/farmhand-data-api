"""
Module containing Map pydantic models.
"""

from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.api.constants import FarmhandMapFilters, SeedRateLevel
from src.api.core.db.models import Map, MapCrop, MapVehicle
from src.api.core.schema.assets import AssetResponse
from src.api.core.schema.crops.precision_farming import SeedRateModel
from src.api.core.schema.maps.farmlands import FarmlandResponse
from src.api.core.schema.mods.mod_desc import (
    ChangeLogResponse,
    DependencyResponse,
)
from src.api.core.schema.pagination import PaginationParams
from src.api.utils import display_name


class MapModel(BaseModel):
    """
    Pydantic model for a Farming Simulator Map.
    """

    id: int
    name: str
    category: FarmhandMapFilters
    author: str
    release_date: date
    version: str
    zip_filename: str
    data_uri: str | None = None

    model_config = ConfigDict(from_attributes=True, arbitrary_types_allowed=True)

    @field_validator("category", mode="before")
    def validate_category(cls, value):
        """
        Convert a Farming Simulator category name into a snake_case map filter name.
        For example, 'European Maps' -> 'map_europe'.

        :param value: The category to convert.
        :return: A snake_case formatted filter string.
        :raises: ValueError if category is not recognised.
        """

        if isinstance(value, FarmhandMapFilters) or value in FarmhandMapFilters:
            return value
        else:
            mapping = {
                "European Maps": FarmhandMapFilters.EUROPEAN_MAPS,
                "North American Maps": FarmhandMapFilters.NORTH_AMERICAN_MAPS,
                "South American Maps": FarmhandMapFilters.SOUTH_AMERICAN_MAPS,
                "Other/Fantasy Maps": FarmhandMapFilters.OTHER_MAPS,
            }

            try:
                return mapping[value]
            except KeyError:
                raise ValueError(
                    f"Invalid category: '{value}', "
                    f"Valid categories are: {[f.value for f in FarmhandMapFilters]}"
                )


class MapVehicleResponse(BaseModel):
    """
    Pydantic model summarising a map's starting vehicle. Full details and specs
    come from GET /vehicles/{id}.
    """

    id: UUID
    name: str
    brand: str | None = None
    category: str | None = None
    image: str | None = None

    @classmethod
    def from_map_vehicle(cls, map_vehicle: MapVehicle) -> MapVehicleResponse:
        """
        Create a pydantic model from a MapVehicle database object.
        :param map_vehicle: A given MapVehicle database object.
        :return: The vehicle summary, named as the in-game shop shows it for the
            selected motor, e.g. "Fendt 728 Vario".
        """
        vehicle = map_vehicle.vehicle
        motor = map_vehicle.motor_configuration
        base_name = (motor and (motor.vehicle_name or motor.name)) or vehicle.name
        return cls(
            id=vehicle.id,
            name=display_name(vehicle.brand, base_name),
            brand=vehicle.brand,
            category=vehicle.display_category,
            image=vehicle.icon_uri,
        )


class MapCropResponse(BaseModel):
    """
    Pydantic model for a crop as resolved for a specific map.
    """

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

    model_config = ConfigDict(from_attributes=True)

    @classmethod
    def from_map_crop(cls, map_crop: MapCrop) -> MapCropResponse:
        """
        Create a pydantic model from a MapCrop database object.
        :param map_crop: A given MapCrop database object.
        :return: The resolved crop summary.
        """
        return cls.model_validate(map_crop)


class MapResponse(BaseModel):
    """
    Pydantic model for the map response object.
    """

    id: int
    name: str
    category: FarmhandMapFilters
    author: str
    release_date: date
    version: str
    description: str | None = None
    tagline: str | None = None
    dependencies: list[DependencyResponse] = []
    assets: list[AssetResponse] = []
    changelogs: list[ChangeLogResponse] = []
    farmlands: list[FarmlandResponse] = []
    vehicles: list[MapVehicleResponse] = []
    crops: list[MapCropResponse] = []
    width: int | None = None
    height: int | None = None

    model_config = ConfigDict(arbitrary_types_allowed=True)

    @classmethod
    def from_map(cls, map_obj: Map) -> MapResponse:
        """
        Create a pydantic model from a map database object.
        :param map_obj: A given map database object.
        :return: A re-structured map pydantic model.
        """
        description: str | None = (
            map_obj.mod_description.description if map_obj.mod_description else None
        )
        tagline: str | None = map_obj.mod_description.tagline if map_obj.mod_description else None
        width: int | None = map_obj.information.width if map_obj.information else None
        height: int | None = map_obj.information.height if map_obj.information else None

        dependencies: list[DependencyResponse] = [
            DependencyResponse.model_validate(d) for d in map_obj.dependencies
        ]
        assets: list[AssetResponse] = [AssetResponse.model_validate(a) for a in map_obj.assets]
        changelogs: list[ChangeLogResponse] = [
            ChangeLogResponse.model_validate(c) for c in map_obj.changelogs
        ]
        farmlands: list[FarmlandResponse] = [
            FarmlandResponse.model_validate(f) for f in map_obj.farmlands
        ]
        vehicles: list[MapVehicleResponse] = [
            MapVehicleResponse.from_map_vehicle(v) for v in map_obj.vehicles
        ]
        crops: list[MapCropResponse] = [MapCropResponse.from_map_crop(c) for c in map_obj.crops]

        return cls(
            id=map_obj.id,
            name=map_obj.name,
            category=FarmhandMapFilters(map_obj.category),
            author=map_obj.author,
            release_date=map_obj.release_date,
            version=map_obj.version,
            description=description,
            tagline=tagline,
            dependencies=dependencies,
            assets=assets,
            changelogs=changelogs,
            farmlands=farmlands,
            vehicles=vehicles,
            crops=crops,
            width=width,
            height=height,
        )


class MapPreviewResponse(BaseModel):
    """
    Pydantic response model for a lightweight map preview.
    """

    id: int
    name: str
    category: FarmhandMapFilters
    author: str
    version: str
    release_date: str
    tagline: str | None = None
    width: int | None = None
    height: int | None = None
    icon_uri: str | None = None
    overview_uri: str | None = None
    farmland_count: int
    starting_farmland_count: int

    model_config = ConfigDict(arbitrary_types_allowed=True)


class MapPreviewQuery(PaginationParams):
    """
    Pydantic model for the GET /maps query parameters.
    """

    category: FarmhandMapFilters | None = None
    search: str | None = Field(default=None, min_length=1)


class MapUploadResponse(BaseModel):
    """
    Pydantic model for pre-signed URL response.
    """

    id: int
    url: str


class MapInformationResponse(BaseModel):
    """
    Pydantic response model for a map's parsed maps.xml information.
    """

    width: int | None = None
    height: int | None = None

    model_config = ConfigDict(from_attributes=True)
