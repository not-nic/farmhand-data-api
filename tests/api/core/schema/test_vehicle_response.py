"""
Tests for VehicleResponseModel, including the grouped `specs` block.
"""

from uuid import uuid4

import pytest

from src.api.core.db.models import Vehicle, VehicleFillUnitConfiguration
from src.api.core.schema.vehicles import VehicleResponseModel


@pytest.fixture
def vehicle() -> Vehicle:
    """
    A fixture of an implement with no specs set.
    """
    return Vehicle(
        id=uuid4(),
        config_path="vehicles/kredo/kredo.xml",
        name="Kredo",
        brand="Lemken",
        category="CULTIVATORS",
        category_label="Cultivator",
        price=10000,
        dlc=None,
    )


def test_vehicle_response_specs_are_populated(vehicle):
    vehicle.weight = 10600
    vehicle.working_speed = 15
    vehicle.working_width = 12.0
    vehicle.needed_power = 300
    body = VehicleResponseModel.from_vehicle(vehicle).model_dump()
    assert body["specs"] == {
        "weight": 10600,
        "working_speed": 15,
        "working_width": 12.0,
        "needed_power": 300,
        "capacity": None,
    }


def test_vehicle_response_specs_are_none_when_unavailable(vehicle):
    body = VehicleResponseModel.from_vehicle(vehicle).model_dump()
    assert body["specs"] == {
        "weight": None,
        "working_speed": None,
        "working_width": None,
        "needed_power": None,
        "capacity": None,
    }


def fill_unit(capacity: float, fill_types=(), categories=()) -> dict:
    return {
        "fill_types": [{"key": key, "label": key.title()} for key in fill_types],
        "fill_type_categories": [{"key": key, "label": key.title()} for key in categories],
        "capacity": capacity,
    }


def test_capacity_is_the_first_configurations_cargo(vehicle):
    """
    A trailer's capacity is its first configuration's cargo, without its own fuel tank.
    """
    vehicle.fill_unit_configurations = [
        VehicleFillUnitConfiguration(
            index=2,
            fill_units=[
                fill_unit(22500, categories=["BULK"]),
                fill_unit(150, fill_types=["DIESEL"]),
            ],
        ),
        VehicleFillUnitConfiguration(index=3, fill_units=[fill_unit(34000, categories=["BULK"])]),
    ]

    assert VehicleResponseModel.from_vehicle(vehicle).specs.capacity == 22500.0


def test_capacity_sums_several_cargo_units(vehicle):
    vehicle.fill_unit_configurations = [
        VehicleFillUnitConfiguration(
            index=1,
            fill_units=[
                fill_unit(3000, fill_types=["SEEDS"]),
                fill_unit(2000, fill_types=["FERTILIZER"]),
            ],
        ),
    ]

    assert VehicleResponseModel.from_vehicle(vehicle).specs.capacity == 5000.0


def test_capacity_is_none_with_only_consumables(vehicle):
    """
    A tractor's diesel and DEF tanks aren't cargo.
    """
    vehicle.fill_unit_configurations = [
        VehicleFillUnitConfiguration(
            index=1,
            fill_units=[fill_unit(400, fill_types=["DIESEL"]), fill_unit(40, fill_types=["DEF"])],
        ),
    ]

    assert VehicleResponseModel.from_vehicle(vehicle).specs.capacity is None
