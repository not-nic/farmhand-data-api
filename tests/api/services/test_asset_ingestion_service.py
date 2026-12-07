"""
Module containing unit tests for the asset ingestion service.
"""

from uuid import uuid4

import pytest
from botocore.exceptions import ClientError
from wand.exceptions import WandException

from src.api.constants import AssetType, ContentType
from src.api.core.db.models import Asset
from src.api.services.assets.asset_ingestion_service import AssetIngestionService


class TestAssetIngestionService:
    """
    Tests for converting pending vehicle assets.
    """

    @pytest.fixture
    def service(self, db, mocker) -> AssetIngestionService:
        assets_service = mocker.MagicMock()
        assets_service.resources_bucket.build_uri.side_effect = lambda key: f"s3://resources/{key}"
        return AssetIngestionService(db, assets_service=assets_service)

    @staticmethod
    def _vehicle_asset() -> Asset:
        return Asset(
            vehicle_id=uuid4(),
            asset_type=AssetType.ICON,
            filename="vehicles/fendt/vario700/store_vario700.dds",
            asset_uri="s3://farmhand-assets/vehicles/fendt/vario700/store_vario700.png",
            is_ingested=False,
        )

    def test_process_vehicle_assets_converts_and_marks_ingested(self, service, mocker):
        asset = self._vehicle_asset()
        mocker.patch.object(
            service.asset_repository, "get_pending_vehicle_assets", return_value=[asset]
        )
        mark_ingested = mocker.patch.object(service.asset_repository, "mark_ingested")

        service.process_vehicle_assets()

        service.assets_service.convert_and_store.assert_called_once_with(
            source_uri="s3://resources/vehicles/fendt/vario700/store_vario700.dds",
            asset_key="vehicles/fendt/vario700/store_vario700.png",
            output_format="png",
            content_type=ContentType.PNG,
        )
        mark_ingested.assert_called_once_with(asset)

    @pytest.mark.parametrize(
        "error",
        [ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject"), WandException("bad dds")],
    )
    def test_process_vehicle_assets_skips_failed_conversions(self, service, mocker, error):
        failing, healthy = self._vehicle_asset(), self._vehicle_asset()
        mocker.patch.object(
            service.asset_repository, "get_pending_vehicle_assets", return_value=[failing, healthy]
        )
        mark_ingested = mocker.patch.object(service.asset_repository, "mark_ingested")
        service.assets_service.convert_and_store.side_effect = [error, None]

        service.process_vehicle_assets()

        mark_ingested.assert_called_once_with(healthy)
