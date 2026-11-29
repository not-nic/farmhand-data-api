"""
Tasks for processing vehicle data in the background.
"""

from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from src.api.core.db.db_setup import db_session
from src.api.core.exceptions import VehicleBundleError
from src.api.core.logger import logger
from src.api.services.vehicles.vehicle_asset_ingestion_service import VehicleAssetIngestionService
from src.api.services.vehicles.vehicle_service import VehicleService


def generate_vehicle_assets() -> None:
    """
    Background task to convert pending vehicle store images into .png
    images in the assets bucket.
    """
    with db_session() as db:
        logger.debug("[VEHICLE TASKS]: Generating pending vehicle assets.")
        VehicleAssetIngestionService(db).process_pending()


def ingest_vehicle_bundle(key: str) -> None:
    """
    Background task to ingest a vehicle bundle from the ingest bucket. Runs in its own
    session, since the request's session is closed once the response is sent.
    :param key: The bundle's object key in the ingest bucket.
    """
    with db_session() as db:
        try:
            result = VehicleService(db).ingest_from_bucket(key)
        except (VehicleBundleError, BadZipFile, ParseError) as exc:
            db.rollback()
            logger.error("[VEHICLE TASKS]: Failed to ingest '%s': %s", key, exc)
            return
        logger.info(
            "[VEHICLE TASKS]: Ingested %d vehicles from '%s' (game %s), %d icons registered, "
            "%d XML parse failures.",
            result.vehicles_upserted,
            key.rsplit("/", 1)[-1],
            result.game_version or "unknown",
            result.assets_registered,
            result.xml_failures,
        )
