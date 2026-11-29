"""
Pydantic response models for vehicles.
"""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

from src.api.core.db.models import Vehicle
from src.api.core.schema.assets.assets import AssetResponse


class VehicleCategoryResponseModel(BaseModel):
    """
    A vehicle shop category, pairing its URL-safe slug with its display label.

    Attributes:
        slug: URL-safe key, usable as the 'category' filter on GET /vehicles.
        label: Display label, e.g. "Medium Tractors".
        count: Number of vehicles in the category.
        image: S3 URI of a preview image for the /assets/resolve endpoint, the store icon of
            the category's most expensive vehicle with an ingested icon. None if it has none.
    """

    slug: str
    label: str
    count: int = 0
    image: str | None = None


class MotorConfigurationResponseModel(BaseModel):
    """
    A motor configuration of a vehicle.
    """

    name: str | None = None
    vehicle_name: str | None = None
    hp: int | None = None
    max_speed: int | None = None
    price: int | None = None

    model_config = ConfigDict(from_attributes=True)


class FillUnitResponseModel(BaseModel):
    """
    A single fill unit with the display text of its fill types and fill type categories,
    e.g. a trailer's fill_type_categories ["Bulk"]. Capacity is in litres.
    """

    fill_types: list[str] = []
    fill_type_categories: list[str] = []
    capacity: float = 0.0

    @field_validator("fill_types", "fill_type_categories", mode="before")
    @classmethod
    def to_labels(cls, value: list) -> list[str]:
        """
        :param value: Stored fill types or categories, each {"key": "FERTILIZER",
            "label": "Solid Fertilizer"}.
        :return: The labels, e.g. ["Solid Fertilizer"].
        """
        return [t.get("label") or t.get("key") if isinstance(t, dict) else t for t in value]


class FillUnitConfigurationResponseModel(BaseModel):
    """
    A fill unit configuration of a vehicle.

    Attributes:
        name: The shop option name, e.g. "Seeds 2000 | Fertilizer 3000",
            or None when the vehicle has a single unnamed option.
    """

    name: str | None = None
    price: int | None = None
    fill_units: list[FillUnitResponseModel] = []

    model_config = ConfigDict(from_attributes=True)


class VehicleSpecsResponseModel(BaseModel):
    """
    The in-game specs of a vehicle. Any of these may be None, e.g. tractors
    have no needed_power.

    Attributes:
        weight: The vehicle's weight, in kg.
        working_speed: The vehicle's working speed, in km/h.
        working_width: The vehicle's working width, in metres.
        needed_power: The power needed to operate the vehicle, in hp.
        capacity: How much the vehicle can carry, in litres: the cargo fill units of its
            first fill unit configuration, without its own fuel or DEF. None if it has no cargo.
    """

    weight: int | None = None
    working_speed: int | None = None
    working_width: float | None = None
    needed_power: int | None = None
    capacity: float | None = None

    model_config = ConfigDict(from_attributes=True)


class VehicleResponseModel(BaseModel):
    """
    A Pydantic Model of a vehicle database object.
    """

    id: UUID
    config_path: str
    name: str
    brand: str | None = None
    category: str | None = None
    price: int | None = None
    dlc: str | None = None
    specs: VehicleSpecsResponseModel
    assets: list[AssetResponse] = []
    motor_configurations: list[MotorConfigurationResponseModel] = []
    fill_unit_configurations: list[FillUnitConfigurationResponseModel] = []

    @classmethod
    def from_vehicle(cls, vehicle: Vehicle) -> VehicleResponseModel:
        """
        Create a pydantic model from a Vehicle database object.
        :param vehicle: A given Vehicle database object.
        :return: The vehicle response.
        """
        return cls(
            id=vehicle.id,
            config_path=vehicle.config_path,
            name=vehicle.name,
            brand=vehicle.brand,
            category=vehicle.display_category,
            price=vehicle.price,
            dlc=vehicle.dlc,
            specs=VehicleSpecsResponseModel.model_validate(vehicle),
            assets=[AssetResponse.model_validate(a) for a in vehicle.assets],
            motor_configurations=[
                MotorConfigurationResponseModel.model_validate(m)
                for m in vehicle.motor_configurations
            ],
            fill_unit_configurations=[
                FillUnitConfigurationResponseModel.model_validate(f)
                for f in vehicle.fill_unit_configurations
            ],
        )


class VehiclesResponseModel(BaseModel):
    """
    Pydantic Response Model for all vehicles.
    """

    vehicles: list[VehicleResponseModel]
