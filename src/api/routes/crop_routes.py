"""
API Routes for Farming Simulator Crops.

The catalogue is ingested through POST /data/crops/ingest, so every route here is read only.

Routes:
    - GET /crops: Get all crops.
    - GET /crops/{fruit_type}: Get a crop by its fruit type.
"""

from fastapi import APIRouter, HTTPException, status

from src.api.core.dependencies import SessionDep
from src.api.core.schema.crops import CropResponse
from src.api.services.crops.crop_service import CropService

router = APIRouter(prefix="/crops", tags=["Crops"])


@router.get("")
async def get_all_crops(db: SessionDep) -> list[CropResponse]:
    """
    Endpoint to get every crop.
    :param db: Database session dependency.
    :return: All crops, ordered by name.
    """
    return [CropResponse.model_validate(crop) for crop in CropService(db).get_crops()]


@router.get("/{fruit_type}")
async def get_crop(db: SessionDep, fruit_type: str) -> CropResponse:
    """
    Endpoint to get a crop by its fruit type.
    :param db: Database session dependency.
    :param fruit_type: A fruit type, ignoring case, e.g. "barley".
    :return: The crop, if it exists.
    """
    crop = CropService(db).get_crop(fruit_type)
    if not crop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Crop not found.")
    return CropResponse.model_validate(crop)
