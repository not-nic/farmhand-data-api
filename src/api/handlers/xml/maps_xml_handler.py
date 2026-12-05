"""
Python module containing a handler for Farming Simulator maps.xml files.
"""

from botocore.exceptions import ClientError
from sqlalchemy.orm import Session

from src.api.builder.base_layer_builder import SOIL_MAP_LAYER_KEY
from src.api.constants import AssetType, XmlHandler
from src.api.core.config import settings
from src.api.core.db.models import Map
from src.api.core.logger import logger
from src.api.core.repositories.farmland_repository import FarmlandRepository
from src.api.core.repositories.info_layer_repository import InfoLayerRepository
from src.api.core.repositories.map_information_repository import MapInformationRepository
from src.api.core.schema.maps.maps_xml import MapsXmlModel
from src.api.handlers.xml.base_xml_handler import BaseXmlHandler
from src.api.parsers.xml.maps_xml_parser import MapsXmlParser
from src.api.services.assets.assets_service import AssetsService
from src.api.services.aws.aws_service import AwsService
from src.api.utils import key_from_s3_uri


class MapsXmlHandler(BaseXmlHandler[MapsXmlModel]):
    """
    Handler class used for processing, persisting a farming simulator mod map 'maps.xml'
    file, creating the overview.dds map asset and registering its soil map.
    """

    key = XmlHandler.MAPS

    # Base game soil maps, converted once and uploaded to the resources bucket.
    BASE_SOIL_MAP_PREFIX = "base-soil-maps/"
    BASE_GAME_MAPS_PATH = "$data/maps/"

    def __init__(
            self,
            db: Session,
            aws_service: AwsService,
            assets_service: AssetsService,
    ) -> None:
        super().__init__(db, aws_service, assets_service)
        self.map_information_repository = MapInformationRepository(db)
        self.info_layer_repository = InfoLayerRepository(db)
        self.farmland_repository = FarmlandRepository(db)
        self.resources_bucket = AwsService(bucket_name=settings.AWS_S3_RESOURCES_BUCKET_NAME)

    def process(self, map_obj: Map) -> None:
        """
        Get, parse, and persist a maps.xml for the given map.
        :param map_obj: The map to process.
        """
        if not map_obj.data_uri:
            logger.warning(
                "[MapsXml-Handler]: Skipped '%s' (%d) — no data_uri.",
                map_obj.name,
                map_obj.id,
            )
            return

        if not map_obj.mod_description or not map_obj.mod_description.config_filename:
            logger.warning(
                "[MapsXml-Handler]: Skipped '%s' (%d) — no config_filename, "
                "ModDescHandler must run first.",
                map_obj.name,
                map_obj.id,
            )
            return

        config_filename = map_obj.mod_description.config_filename
        content = self._get(f"{map_obj.data_uri}/config/{config_filename}")
        parsed: MapsXmlModel = MapsXmlParser().parse(content)
        self._store(map_obj, parsed)

    def _store(self, map_obj: Map, parsed: MapsXmlModel, **kwargs) -> None:
        """
        Persist all data extracted from a maps.xml file.

        :param map_obj: The parent map.
        :param parsed: The parsed MapsXmlModel.
        """
        self.map_information_repository.upsert(
            map_id=map_obj.id,
            width=parsed.width,
            height=parsed.height,
            map_i3d_filename=parsed.map_i3d_filename,
            farmlands_filename=parsed.farmlands_filename,
            fields_filename=parsed.fields_filename,
            fill_types_filename=parsed.fill_types_filename,
            soil_map_path=parsed.soil_map_path,
        )

        if parsed.soil_map_path:
            self._register_soil_map(map_obj, parsed.soil_map_path)

        if parsed.overview_filename:
            self._register_asset(map_obj, parsed.overview_filename, AssetType.OVERVIEW)

    def _register_soil_map(self, map_obj: Map, soil_map_path: str) -> None:
        """
        Point the map's soil map layer at the file named in maps.xml, clearing
        its farmlands' soil types when the source changes so they're recomputed.

        :param map_obj: The parent map.
        :param soil_map_path: The <precisionFarming><soilMap> filename.
        """
        if soil_map_path.startswith(self.BASE_GAME_MAPS_PATH):
            grle_filename, asset_uri = None, self._base_soil_map_uri(soil_map_path)
        else:
            grle_filename, asset_uri = self._grle_filename(soil_map_path), None

        existing = self.info_layer_repository.get_by_map_and_key(map_obj.id, SOIL_MAP_LAYER_KEY)
        if existing and existing.grle_filename == grle_filename and (
            asset_uri is None or existing.asset_uri == asset_uri
        ):
            return

        if not asset_uri and not self._is_extracted(map_obj, grle_filename):
            logger.warning(
                "[%s]: '%s' (%d) soil map '%s' not found, the generic soil map will be used.",
                self.name,
                map_obj.name,
                map_obj.id,
                soil_map_path,
            )
            return

        layer = self.info_layer_repository.upsert(
            map_id=map_obj.id, layer_key=SOIL_MAP_LAYER_KEY, grle_filename=grle_filename
        )
        self.info_layer_repository.update(
            layer, asset_uri=asset_uri, is_ingested=asset_uri is not None
        )

        for farmland in self.farmland_repository.get_by_map_id(map_obj.id):
            self.farmland_repository.update(farmland, soil_types=None)

    def _base_soil_map_uri(self, soil_map_path: str) -> str | None:
        """
        Resolve a base game soil map path to its converted copy in the resources bucket.

        :param soil_map_path: E.g. "$data/maps/mapEU/data/soilMap.grle".
        :return: The soil map's S3 URI, or None if there's no copy for that map.
        """
        base_map = soil_map_path.removeprefix(self.BASE_GAME_MAPS_PATH).split("/", 1)[0]
        key = f"{self.BASE_SOIL_MAP_PREFIX}{base_map}.png"

        try:
            self.resources_bucket.get_object_size(key)
        except ClientError:
            return None

        return self.resources_bucket.build_uri(key)

    def _is_extracted(self, map_obj: Map, grle_filename: str | None) -> bool:
        """
        Check a map's .grle was extracted into its data folder.

        :param map_obj: The parent map.
        :param grle_filename: The .grle filename, e.g. "infoLayer_soilMap.grle".
        :return: True if the file exists.
        """
        if not grle_filename:
            return False

        try:
            self.aws_service.get_object_size(
                key_from_s3_uri(f"{map_obj.data_uri}/data/{grle_filename}")
            )
        except ClientError:
            return False

        return True

    @staticmethod
    def _grle_filename(soil_map_path: str) -> str:
        """
        :param soil_map_path: E.g. "maps/data/infoLayer_soilMap.grle".
        :return: The .grle filename extraction stores it under, e.g. "infoLayer_soilMap.grle".
        """
        stem = soil_map_path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        return f"{stem}.grle"
