"""
Python module containing an asset ingestion service, to ingest non-converted .dds
assets into a web-friendly format and make them publicly accessible to the asset
bucket via pre-signed URLs.
"""

from collections.abc import Callable
from functools import partial

from botocore.exceptions import ClientError
from sqlalchemy.orm import Session
from wand.exceptions import WandException

from src.api.constants import ContentType
from src.api.core.config import settings
from src.api.core.db.models import Asset, Map
from src.api.core.logger import logger
from src.api.core.repositories.asset_repository import AssetRepository
from src.api.services.assets.assets_service import AssetsService
from src.api.services.maps.map_service import MapService
from src.api.utils import key_from_s3_uri


class AssetIngestionService:
    """
    Python service class to process image assets and put them into
    the asset bucket.
    """

    VEHICLE_OUTPUT_FORMAT: str = "png"

    def __init__(self, db: Session, assets_service: AssetsService | None = None):
        self.assets_service = assets_service or AssetsService(db)
        self.map_service = MapService(db)
        self.asset_repository = AssetRepository(db)

    def process_map_assets(self) -> None:
        """
        Get pending map assets and convert them from a .dds into a .webp
        image that is accessible to the assets bucket.
        """
        pending: list[Asset] = self.asset_repository.get_pending_map_assets(
            limit=settings.MAX_ASSET_INGESTION_BATCH
        )

        if not pending:
            return

        ingested: list[int] = []

        for asset in pending:
            map_obj: Map = self.map_service.get_map_by_id(asset.map_id)
            if not map_obj or not map_obj.data_uri:
                logger.warning(
                    "[Asset-Ingestion]: Skipping map_id=%d filename='%s' — no data_uri.",
                    asset.map_id,
                    asset.filename,
                )
                continue

            convert = partial(
                self.assets_service.store_converted_image,
                asset.map_id,
                map_obj.data_uri,
                asset.filename,
            )
            if self._ingest(asset, f"map_id={asset.map_id}", convert):
                ingested.append(asset.map_id)

        logger.info(
            "[Asset-Ingestion]: %d/%d asset(s) ingested. map_ids=%s",
            len(ingested),
            len(pending),
            ingested,
        )

    def process_vehicle_assets(self) -> None:
        """
        Get pending vehicle assets and convert them from a .dds into a .png
        image that is accessible to the assets bucket.
        """
        pending: list[Asset] = self.asset_repository.get_pending_vehicle_assets(
            limit=settings.MAX_VEHICLE_ASSET_INGESTION_BATCH
        )

        if not pending:
            return

        ingested = sum(
            self._ingest(asset, f"vehicle_id={asset.vehicle_id}", self._vehicle_converter(asset))
            for asset in pending
        )

        logger.info("[Asset-Ingestion]: %d/%d vehicle asset(s) ingested.", ingested, len(pending))

    def _vehicle_converter(self, asset: Asset) -> Callable[[], str]:
        """
        :param asset: A pending vehicle asset.
        :return: A callable that converts and stores the vehicle's store image.
        """
        return partial(
            self.assets_service.convert_and_store,
            source_uri=self.assets_service.resources_bucket.build_uri(asset.filename),
            asset_key=key_from_s3_uri(asset.asset_uri),
            output_format=self.VEHICLE_OUTPUT_FORMAT,
            content_type=ContentType.PNG,
        )

    def _ingest(self, asset: Asset, owner: str, convert: Callable[[], object]) -> bool:
        """
        Convert an asset and mark it ingested, logging any failure.
        :param asset: The pending asset.
        :param owner: The owner for log messages, e.g. "map_id=1".
        :param convert: Converts and stores the asset.
        :return: True if the asset was ingested.
        """
        try:
            convert()
        except ClientError as exc:
            logger.error(
                "[Asset-Ingestion]: Failed to fetch %s filename='%s' from S3: %s",
                owner,
                asset.filename,
                exc,
            )
            return False
        except WandException as exc:
            logger.error(
                "[Asset-Ingestion]: Failed to convert %s filename='%s': %s",
                owner,
                asset.filename,
                exc,
            )
            return False

        self.asset_repository.mark_ingested(asset)
        return True
