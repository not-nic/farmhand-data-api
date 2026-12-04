"""
Module containing unit tests for registering a map's soil map from its maps.xml.
"""

import pytest

from src.api.builder.base_layer_builder import SOIL_MAP_LAYER_KEY
from src.api.core.config import settings
from src.api.core.repositories.farmland_repository import FarmlandRepository
from src.api.core.repositories.info_layer_repository import InfoLayerRepository
from src.api.handlers.xml.maps_xml_handler import MapsXmlHandler
from src.api.parsers.xml.maps_xml_parser import MapsXmlParser
from src.api.services.aws.aws_service import AwsService
from tests.utils import load_test_resource

BASE_SOIL_MAP = "$data/maps/mapEU/data/soilMap.grle"
BASE_SOIL_MAP_KEY = "base-soil-maps/mapEU.png"


class TestMapsXmlSoilMap:
    """
    Tests for MapsXmlHandler._register_soil_map.
    """

    @pytest.fixture
    def map_obj(self, make_map, mock_s3):
        _, bucket = mock_s3
        return make_map(data_uri=f"s3://{bucket}/1/FS25_Test")

    @pytest.fixture
    def handler(self, db, mock_s3, mocker) -> MapsXmlHandler:
        return MapsXmlHandler(db, AwsService(), mocker.MagicMock())

    @pytest.fixture
    def farmland(self, db, map_obj):
        layer = InfoLayerRepository(db).create(map_id=map_obj.id, layer_key="farmlands")
        return FarmlandRepository(db).create(
            map_id=map_obj.id, info_layer_id=layer.id, number=1, soil_types={}
        )

    def test_parses_soil_map_path(self):
        parsed = MapsXmlParser().parse(load_test_resource("maps.xml").encode())

        assert parsed.soil_map_path == "maps/data/infoLayer_soilMap.grle"

    def test_base_game_soil_map_uses_resources_copy(self, db, handler, map_obj, farmland, mock_s3):
        client, _ = mock_s3
        client.put_object(Bucket=settings.AWS_S3_RESOURCES_BUCKET_NAME, Key=BASE_SOIL_MAP_KEY, Body=b"png")

        handler._register_soil_map(map_obj, BASE_SOIL_MAP)

        layer = InfoLayerRepository(db).get_by_map_and_key(map_obj.id, SOIL_MAP_LAYER_KEY)
        assert layer.grle_filename is None
        assert layer.asset_uri == f"s3://{settings.AWS_S3_RESOURCES_BUCKET_NAME}/{BASE_SOIL_MAP_KEY}"
        assert layer.is_ingested is True
        assert FarmlandRepository(db).get_by_id(farmland.id).soil_types is None

    def test_missing_base_game_soil_map_is_skipped(self, db, handler, map_obj, farmland):
        handler._register_soil_map(map_obj, "$data/maps/mapUS/data/soilMap.grle")

        assert InfoLayerRepository(db).get_by_map_and_key(map_obj.id, SOIL_MAP_LAYER_KEY) is None
        assert FarmlandRepository(db).get_by_id(farmland.id).soil_types == {}

    def test_own_soil_map_is_registered_for_conversion(self, db, handler, map_obj, mock_s3):
        client, bucket = mock_s3
        client.put_object(Bucket=bucket, Key="1/FS25_Test/data/soilMap.grle", Body=b"grle")

        handler._register_soil_map(map_obj, "map/data/soilMap.grle")

        layer = InfoLayerRepository(db).get_by_map_and_key(map_obj.id, SOIL_MAP_LAYER_KEY)
        assert layer.grle_filename == "soilMap.grle"
        assert layer.is_ingested is False

    def test_missing_own_soil_map_is_skipped(self, db, handler, map_obj):
        handler._register_soil_map(map_obj, "map/data/soilMap.grle")

        assert InfoLayerRepository(db).get_by_map_and_key(map_obj.id, SOIL_MAP_LAYER_KEY) is None

    def test_unchanged_soil_map_keeps_its_state(self, db, handler, map_obj, farmland):
        InfoLayerRepository(db).create(
            map_id=map_obj.id,
            layer_key=SOIL_MAP_LAYER_KEY,
            grle_filename="infoLayer_soilMap.grle",
            asset_uri="s3://ingest/1/FS25_Test/data/infoLayer_soilMap.png",
            is_ingested=True,
        )

        handler._register_soil_map(map_obj, "maps/data/infoLayer_soilMap.grle")

        layer = InfoLayerRepository(db).get_by_map_and_key(map_obj.id, SOIL_MAP_LAYER_KEY)
        assert layer.is_ingested is True
        assert FarmlandRepository(db).get_by_id(farmland.id).soil_types == {}
