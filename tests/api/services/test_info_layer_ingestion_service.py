"""
Module containing unit tests for converting info layer .grle files into .pngs.
"""

import pytest
from botocore.exceptions import ClientError

from src.api.core.repositories.info_layer_repository import InfoLayerRepository
from src.api.services.assets.info_layer_ingestion_service import InfoLayerIngestionService

GRLE_KEY = "1/FS25_Test/data/infoLayer_farmlands.grle"
PNG_KEY = "1/FS25_Test/data/infoLayer_farmlands.png"


class TestInfoLayerIngestionService:
    """
    Tests for converting a single info layer.
    """

    @pytest.fixture
    def layer(self, db, make_map, mock_s3):
        _, bucket = mock_s3
        map_obj = make_map(data_uri=f"s3://{bucket}/1/FS25_Test")
        return InfoLayerRepository(db).create(
            map_id=map_obj.id, layer_key="farmlands", grle_filename="infoLayer_farmlands.grle"
        )

    def test_converts_the_grle(self, db, layer, mock_s3, mocker):
        client, bucket = mock_s3
        client.put_object(Bucket=bucket, Key=GRLE_KEY, Body=b"grle")
        service = InfoLayerIngestionService(db)
        mocker.patch.object(service.image_converter, "from_grle", return_value=b"png")

        service._convert_layer(layer)

        assert layer.is_ingested is True
        assert layer.asset_uri == f"s3://{bucket}/{PNG_KEY}"
        assert client.get_object(Bucket=bucket, Key=PNG_KEY)["Body"].read() == b"png"

    def test_reuses_the_png_when_the_grle_was_deleted(self, db, layer, mock_s3, mocker):
        client, bucket = mock_s3
        client.put_object(Bucket=bucket, Key=PNG_KEY, Body=b"png")
        service = InfoLayerIngestionService(db)
        from_grle = mocker.patch.object(service.image_converter, "from_grle")

        service._convert_layer(layer)

        from_grle.assert_not_called()
        assert layer.is_ingested is True
        assert layer.asset_uri == f"s3://{bucket}/{PNG_KEY}"

    def test_raises_when_neither_file_exists(self, db, layer):
        with pytest.raises(ClientError):
            InfoLayerIngestionService(db)._convert_layer(layer)

        assert layer.is_ingested is False
