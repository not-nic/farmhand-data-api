from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status

from src.api.builder.farmland_builder import FarmlandBuilder
from src.api.constants import IngestionStatus, XmlHandler
from src.api.core.dependencies import SessionDep
from src.api.core.exceptions import CropBundleError, VehicleBundleError
from src.api.core.schema.maps.farmlands import FarmlandRescaleRequest
from src.api.services.crops.crop_service import CropService
from src.api.services.maps.map_ingestion_service import MapIngestionService
from src.api.services.vehicles.vehicle_service import VehicleService
from src.api.tasks.crop_tasks import ingest_crop_bundle
from src.api.tasks.vehicle_tasks import ingest_vehicle_bundle

router = APIRouter(prefix="/data", tags=["Data"])


@router.post("/reingest/{mod_id}", status_code=status.HTTP_202_ACCEPTED)
async def reingest_mod(
    mod_id: int,
    db: SessionDep,
    background_tasks: BackgroundTasks,
    mod_type: Literal["map"] = Query(default="map", description="The type of mod to reingest."),
    stage: Annotated[
        IngestionStatus, Query(description="The stage to re-ingest from.")
    ] = IngestionStatus.PENDING,
    handlers: Annotated[
        list[XmlHandler] | None,
        Query(description="Only re-run these XML handlers. Requires stage=EXTRACTED."),
    ] = None,
):
    """
    Manually trigger the re-ingestion of a given mod from a given stage.

    :param mod_id: (int) The ModHub ID of the mod to reingest.
    :param mod_type: (str) The type of mod to reingest e.g. 'map'.
    :param stage: (IngestionStatus) A stage to reingest from.
    :param handlers: (list[XmlHandler] | None) Only re-run these XML handlers.
        Requires stage=EXTRACTED.
    :param db: The database session dependency.
    :param background_tasks: The Background tasks dependency.
    """
    if mod_type != "map":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{mod_type}' is not a valid mod_type."
        )

    if stage not in MapIngestionService.VALID_STAGES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot reingest from stage '{stage.value}'.",
        )

    handlers = handlers or None

    if handlers and stage != IngestionStatus.EXTRACTED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Handlers can only be selected when reingesting from stage 'EXTRACTED'.",
        )

    background_tasks.add_task(MapIngestionService(db=db).reingest_map, mod_id, stage, handlers)

    message = f"Started re-ingest for map '{mod_id}' from stage '{stage.value}'"
    if handlers:
        message += f" (handlers: {', '.join(h.value for h in handlers)})"
    return {"message": message}


@router.post("/reingest", status_code=status.HTTP_202_ACCEPTED)
async def reingest_all_mods(
    db: SessionDep,
    background_tasks: BackgroundTasks,
    mod_type: Literal["map"] = Query(default="map", description="The type of mod to reingest."),
    stage: Annotated[
        IngestionStatus, Query(description="The stage to re-ingest from.")
    ] = IngestionStatus.PENDING,
    handlers: Annotated[
        list[XmlHandler] | None,
        Query(description="Only re-run these XML handlers. Requires stage=EXTRACTED."),
    ] = None,
):
    """
    Re-ingest every mod of a given type optionally starting from a later stage.

    :param mod_type: (str) The type of mod to reingest e.g. 'map'.
    :param stage: (IngestionStatus) A stage to reingest from.
    :param handlers: (list[XmlHandler] | None) Only re-run these XML handlers.
        Requires stage=EXTRACTED.
    :param db: The database session dependency.
    :param background_tasks: The Background tasks dependency.
    """
    if mod_type != "map":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{mod_type}' is not a valid mod_type."
        )

    if stage not in MapIngestionService.VALID_STAGES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot reingest from stage '{stage.value}'.",
        )

    handlers = handlers or None

    if handlers and stage != IngestionStatus.EXTRACTED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Handlers can only be selected when reingesting from stage 'EXTRACTED'.",
        )

    background_tasks.add_task(MapIngestionService(db=db).reingest_all_maps, stage, handlers)

    message = f"Started re-ingest for all maps from stage '{stage.value}'"
    if handlers:
        message += f" (handlers: {', '.join(h.value for h in handlers)})"
    return {"message": message}


@router.post("/vehicles/ingest", status_code=status.HTTP_202_ACCEPTED)
async def ingest_vehicles(
    db: SessionDep,
    background_tasks: BackgroundTasks,
    key: Annotated[
        str | None,
        Query(
            description=(
                "Object key of a vehicle bundle in the resources bucket, e.g. "
                f"'{VehicleService.BUNDLE_PREFIX}vehicles-1.4.1-20261128.zip'. "
                "Defaults to the newest bundle."
            )
        ),
    ] = None,
):
    """
    Ingest the vehicle catalogue from a bundle built by farmhand-vehicle-scraper and
    uploaded to the resources bucket. The ingest runs in the background, its summary is logged.

    :param db: The database session dependency.
    :param background_tasks: The Background tasks dependency.
    :param key: (str | None) The bundle's object key, or None for the newest bundle.
    :raises HTTPException: 400 if the key is not a .zip, 404 if no such bundle exists.
    """
    if key is not None and not key.lower().endswith(".zip"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="key must be a .zip vehicle bundle.",
        )

    try:
        key = VehicleService(db).resolve_bundle_key(key)
    except VehicleBundleError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None

    background_tasks.add_task(ingest_vehicle_bundle, key)
    return {"message": f"Started vehicle ingest from '{key}'", "key": key}


@router.post("/crops/ingest", status_code=status.HTTP_202_ACCEPTED)
async def ingest_crops(
    db: SessionDep,
    background_tasks: BackgroundTasks,
    key: Annotated[
        str | None,
        Query(
            description=(
                "Object key of a crop bundle in the resources bucket, e.g. "
                f"'{CropService.BUNDLE_PREFIX}crops-1.25.1.0-20261206.zip'. "
                "Defaults to the newest bundle."
            )
        ),
    ] = None,
):
    """
    Ingest the crop catalogue from a crop bundle uploaded to the resources bucket.
    The ingest runs in the background, its summary is logged.

    :param db: The database session dependency.
    :param background_tasks: The Background tasks dependency.
    :param key: (str | None) The bundle's object key, or None for the newest bundle.
    :raises HTTPException: 400 if the key is not a .zip, 404 if no such bundle exists.
    """
    if key is not None and not key.lower().endswith(".zip"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="key must be a .zip crop bundle.",
        )

    try:
        key = CropService(db).resolve_bundle_key(key)
    except CropBundleError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None

    background_tasks.add_task(ingest_crop_bundle, key)
    return {"message": f"Started crop ingest from '{key}'", "key": key}


@router.post("/{mod_id}/rescale", status_code=status.HTTP_200_OK)
async def rescale_farmlands(
    mod_id: int,
    payload: FarmlandRescaleRequest,
    db: SessionDep,
):
    """
    Apply a linear scale+offset transform to a map's stored farmland
    coordinates.

    Intended to be used by a frontend to the data-api to visually adjust
    a maps overview, farmland size, or any other data and overwrite it
    with a scaling factor.

    :param mod_id: The ModHub ID of the map whose farmlands to rescale.
    :param payload: The transform to apply, and whether to dry-run it.
    :param db: The database session dependency.
    """
    farmland_builder: FarmlandBuilder = FarmlandBuilder(db)

    try:
        result: dict = farmland_builder.rescale_farmlands(
            map_id=mod_id,
            offset_x=payload.offset_x,
            offset_y=payload.offset_y,
            scale_x=payload.scale_x,
            scale_y=payload.scale_y,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return result
