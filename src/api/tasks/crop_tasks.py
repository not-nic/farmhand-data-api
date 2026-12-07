"""
Tasks for processing crop data in the background.
"""

from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from src.api.core.db.db_setup import db_session
from src.api.core.exceptions import CropBundleError
from src.api.core.logger import logger
from src.api.services.crops.crop_service import CropService


def ingest_crop_bundle(key: str) -> None:
    """
    Background task to ingest a crop bundle from the resources bucket. Runs in its own
    session, since the request's session is closed once the response is sent.
    :param key: The bundle's object key in the resources bucket.
    """
    with db_session() as db:
        try:
            result = CropService(db).ingest_from_bucket(key)
        except (CropBundleError, BadZipFile, ParseError) as exc:
            db.rollback()
            logger.error("[CROP TASKS]: Failed to ingest '%s': %s", key, exc)
            return
        logger.info(
            "[CROP TASKS]: Ingested %d crops from '%s' (game %s), %d XML parse failures, "
            "%d missing prices.",
            result.crops_upserted,
            key.rsplit("/", 1)[-1],
            result.game_version or "unknown",
            result.xml_failures,
            len(result.missing_prices),
        )
