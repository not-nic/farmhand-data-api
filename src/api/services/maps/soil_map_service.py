"""
Python module containing a service to register a map's Precision Farming soil map.
"""

from botocore.exceptions import ClientError
from sqlalchemy.orm import Session

from src.api.builder.base_layer_builder import SOIL_MAP_LAYER_KEY
from src.api.constants import BaseGameSoilMap
from src.api.core.config import settings
from src.api.core.db.models import Map
from src.api.core.logger import logger
from src.api.core.repositories.farmland_repository import FarmlandRepository
from src.api.core.repositories.info_layer_repository import InfoLayerRepository
from src.api.services.aws.aws_service import AwsService
from src.api.utils import key_from_s3_uri


class SoilMapService:
    """
    Service class to point a map's soil map layer at its own .grle, or at a
    converted base game soil map in the resources bucket.
    """

    BASE_GAME_MAPS_PATH = "$data/maps/"

    def __init__(self, db: Session, aws_service: AwsService) -> None:
        self.aws_service = aws_service
        self.info_layer_repository = InfoLayerRepository(db)
        self.farmland_repository = FarmlandRepository(db)
        self.resources_bucket = AwsService(bucket_name=settings.AWS_S3_RESOURCES_BUCKET_NAME)

    @classmethod
    def is_base_game_path(cls, soil_map_path: str | None) -> bool:
        """
        :param soil_map_path: A soil map path, e.g. "$data/maps/mapEU/data/infoLayer_soilMaps.grle".
        :return: True if the path points into the base game's maps.
        """
        return bool(soil_map_path) and soil_map_path.startswith(cls.BASE_GAME_MAPS_PATH)

    def register(self, map_obj: Map, soil_map_path: str) -> None:
        """
        Point the map's soil map layer at the given file, clearing its
        farmlands' soil types when the source changes so they're recomputed.

        :param map_obj: The parent map.
        :param soil_map_path: The soil map path from maps.xml or the map's i3d.
        """
        if self.is_base_game_path(soil_map_path):
            self._register_base_game(map_obj, soil_map_path)
        else:
            self._register_own(map_obj, soil_map_path)

    def _register_base_game(self, map_obj: Map, soil_map_path: str) -> None:
        """
        Point the soil map layer at a converted base game soil map. An unknown
        map or a missing copy registers nothing, so the generic soil map is used.

        :param map_obj: The parent map.
        :param soil_map_path: E.g. "$data/maps/mapEU/data/infoLayer_soilMaps.grle".
        """
        asset_uri = self._base_soil_map_uri(soil_map_path)

        if not asset_uri:
            logger.warning(
                "[SoilMapService]: '%s' (%d) soil map '%s' not found, the generic soil map will be used.",
                map_obj.name,
                map_obj.id,
                soil_map_path,
            )
            return

        existing = self.info_layer_repository.get_by_map_and_key(map_obj.id, SOIL_MAP_LAYER_KEY)
        if existing and existing.grle_filename is None and existing.asset_uri == asset_uri:
            return

        self._replace_layer(map_obj, grle_filename=None, asset_uri=asset_uri, is_ingested=True)

    def _register_own(self, map_obj: Map, soil_map_path: str) -> None:
        """
        Point the soil map layer at the map's own .grle, for conversion.

        :param map_obj: The parent map.
        :param soil_map_path: E.g. "maps/data/infoLayer_soilMap.grle".
        """
        grle_filename = self._grle_filename(soil_map_path)

        existing = self.info_layer_repository.get_by_map_and_key(map_obj.id, SOIL_MAP_LAYER_KEY)
        if existing and existing.grle_filename == grle_filename:
            return

        if not self._is_extracted(map_obj, grle_filename):
            return

        self._replace_layer(map_obj, grle_filename=grle_filename, asset_uri=None, is_ingested=False)

    def _replace_layer(
        self, map_obj: Map, grle_filename: str | None, asset_uri: str | None, is_ingested: bool
    ) -> None:
        """
        Upsert the soil map layer and clear the map's soil types so they're recomputed.

        :param map_obj: The parent map.
        :param grle_filename: The map's own .grle, or None for a base game soil map.
        :param asset_uri: The converted base game soil map's URI, or None to convert the .grle.
        :param is_ingested: Whether the layer needs no conversion.
        """
        layer = self.info_layer_repository.upsert(
            map_id=map_obj.id, layer_key=SOIL_MAP_LAYER_KEY, grle_filename=grle_filename
        )
        self.info_layer_repository.update(layer, asset_uri=asset_uri, is_ingested=is_ingested)

        for farmland in self.farmland_repository.get_by_map_id(map_obj.id):
            self.farmland_repository.update(farmland, soil_types=None)

    def _base_soil_map_uri(self, soil_map_path: str) -> str | None:
        """
        Resolve a base game soil map path to its converted copy in the resources bucket.

        :param soil_map_path: E.g. "$data/maps/mapEU/data/infoLayer_soilMaps.grle".
        :return: The soil map's S3 URI, or None for an unknown map or a missing copy.
        """
        base_map = BaseGameSoilMap.from_path(soil_map_path)
        if not base_map:
            return None

        try:
            self.resources_bucket.get_object_size(base_map.resource_key)
        except ClientError:
            return None

        return self.resources_bucket.build_uri(base_map.resource_key)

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
