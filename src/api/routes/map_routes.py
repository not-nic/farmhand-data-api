"""
API Routes for Farming Simulator Maps.

Routes:
    - GET /maps: Get map previews.
    - GET /maps/{map_id}: Get a map by its ModHub ID.
"""

from fastapi import APIRouter, HTTPException, status

from src.api.constants import FarmhandMapFilters
from src.api.core.dependencies import SessionDep
from src.api.core.schema.maps import (
    MapPreviewsResponse,
    MapResponse,
)
from src.api.services.maps.map_service import MapService

router = APIRouter(prefix="/maps", tags=["Maps"])


@router.get("", status_code=status.HTTP_200_OK)
async def get_maps(
    db: SessionDep,
    category: FarmhandMapFilters | None = None,
) -> MapPreviewsResponse:
    """
    Get a preview of every available map.
    :param db: Database session dependency.
    :param category: (Optional) restrict to a single map category, e.g. "map_europe".
    :return: Map previews, ordered by name.
    """
    try:
        previews = MapService(db).get_map_previews(category=category)
        return MapPreviewsResponse(maps=previews, count=len(previews))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/{map_id}", status_code=status.HTTP_200_OK)
async def get_map_by_id(map_id: int, db: SessionDep) -> MapResponse:
    """
    Get a single Farming Simulator map by its ModHub ID.
    :param map_id: The ModHub ID of the map.
    :param db: Database session dependency.
    :return: Map and its data.
    """
    try:
        map_obj = MapService(db).get_map_by_id(map_id)

        if not map_obj:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Map not found.")

        return MapResponse.from_map(map_obj)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
