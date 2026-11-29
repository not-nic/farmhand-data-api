"""
API Routes for Farming Simulator Vehicles.

The catalogue is ingested through POST /data/vehicles/ingest, so every route here is read only.

Routes:
    - GET /vehicles: Get all vehicles, optionally filtered by category and brand.
    - GET /vehicles/categories: Get every vehicle category slug and label.
    - GET /vehicles/{id}: Get a vehicle by its ID.
"""

from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from src.api.core.db.models import Vehicle
from src.api.core.dependencies import SessionDep
from src.api.core.schema.vehicles import (
    VehicleCategoryResponseModel,
    VehicleResponseModel,
    VehiclesResponseModel,
)
from src.api.services.vehicles.vehicle_service import VehicleService

router = APIRouter(prefix="/vehicles", tags=["Vehicles"])


@router.get("/categories")
async def get_vehicle_categories(db: SessionDep) -> list[VehicleCategoryResponseModel]:
    """
    Endpoint to get every vehicle shop category, with its slug, display label, vehicle
    count and a preview image, e.g. {"slug": "medium_tractors", "label": "Medium Tractors",
    "count": 42, "image": "s3://.../store_vario700.png"}.

    Declared before GET /{id} so "/vehicles/categories" is not parsed as a UUID.

    :param db: Database session dependency.
    :return: Categories sorted by label, including empty ones (count 0, image None). Each
        slug is usable directly as the 'category' query parameter on GET /vehicles, and
        each image resolves through GET /assets/resolve.
    """
    return VehicleService(db).get_categories()


@router.get("/{id}")
async def get_vehicle(db: SessionDep, id: UUID) -> VehicleResponseModel:
    """
    Endpoint to get a vehicle by its ID.

    :param db: Database session dependency.
    :param id: The ID of a vehicle.
    :return: A Vehicle object if it exists.
    """
    vehicle: Vehicle = VehicleService(db).get_vehicle_by_id(id)

    if not vehicle:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Vehicle not found.",
        )

    return VehicleResponseModel.from_vehicle(vehicle)


@router.get("/")
async def get_all_vehicles(
    db: SessionDep, category: str | None = None, brand: str | None = None
) -> VehiclesResponseModel:
    """
    Endpoint to get all vehicles, optionally filtered.

    :param db: Database session dependency.
    :param category: (Optional) category slug (e.g. "medium_tractors"), label,
        or raw key, e.g. "Medium Tractors"/"TRACTORSM".
    :param brand: (Optional) display brand, e.g. "John Deere".
    :return: A list of matching Vehicle objects.
    """
    vehicles: list[Vehicle] = VehicleService(db).filter_vehicles(category=category, brand=brand)

    return VehiclesResponseModel(
        vehicles=[VehicleResponseModel.from_vehicle(v) for v in vehicles]
    )
