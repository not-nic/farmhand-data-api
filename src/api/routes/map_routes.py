"""
API Routes for Farming Simulator Maps.

Routes:
    - GET /maps: Get map previews.
    - GET /maps/{map_id}: Get a map by its ModHub ID.
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from src.api.core.dependencies import SessionDep
from src.api.core.schema.maps import (
    MapPreviewQuery,
    MapPreviewResponse,
    MapResponse,
)
from src.api.core.schema.pagination import Page
from src.api.services.maps.map_service import MapService

router = APIRouter(prefix="/maps", tags=["Maps"])


@router.get("", status_code=status.HTTP_200_OK)
async def get_maps(
    db: SessionDep,
    query: Annotated[MapPreviewQuery, Query()],
) -> Page[MapPreviewResponse]:
    """
    Get a page of map previews.
    :param db: Database session dependency.
    :param query: (MapPreviewQuery) optional category and name/author search, plus limit and offset.
    :return: (Page[MapPreviewResponse]) a page of map previews, ordered by name.
    """
    try:
        return MapService(db).get_map_previews(query)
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
