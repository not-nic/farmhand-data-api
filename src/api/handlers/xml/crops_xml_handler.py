"""
Python module containing a handler for resolving a Farming Simulator map's crops.
"""

from sqlalchemy.orm import Session

from src.api.constants import BaseGamePathPrefix, MapCropOrigin, XmlHandler
from src.api.core.db.models import Crop, Map, MapCrop
from src.api.core.logger import logger
from src.api.core.repositories import CropRepository, MapCropRepository
from src.api.core.schema.crops import FoliageCropModel
from src.api.core.schema.crops.precision_farming import PrecisionFarmingCropModel
from src.api.handlers.xml.base_xml_handler import BaseXmlHandler
from src.api.parsers.xml.crops.fill_types_parser import FillTypesXmlParser
from src.api.parsers.xml.crops.foliage_parser import FoliageXmlParser
from src.api.parsers.xml.crops.fruit_types_parser import FruitTypesXmlParser
from src.api.parsers.xml.crops.precision_farming_parser import PrecisionFarmingXmlParser
from src.api.parsers.xml.maps_xml_parser import MapsXmlParser
from src.api.services.assets.assets_service import AssetsService
from src.api.services.aws.aws_service import AwsService
from src.api.utils import label_from_key


class CropsXmlHandler(BaseXmlHandler[list[MapCrop]]):
    """
    Handler class used for resolving a Farming Simulator map's crops from its
    map.xml, combining the base crop catalogue with any map-authored foliage,
    fill type and Precision Farming overrides.
    """

    key = XmlHandler.CROPS

    def __init__(
        self,
        db: Session,
        aws_service: AwsService,
        assets_service: AssetsService | None = None,
    ) -> None:
        super().__init__(db, aws_service, assets_service)
        self.crop_repository = CropRepository(db)
        self.map_crop_repository = MapCropRepository(db)

    def process(self, map_obj: Map) -> None:
        """
        Get, resolve, and persist the crops for the given map.
        :param map_obj: The map to process.
        """
        if not map_obj.data_uri:
            logger.warning(
                "[CropsXml-Handler]: Skipped '%s' (%d) — no data_uri.",
                map_obj.name,
                map_obj.id,
            )
            return

        if not map_obj.mod_description or not map_obj.mod_description.config_filename:
            logger.warning(
                "[CropsXml-Handler]: Skipped '%s' (%d) — no config_filename, "
                "ModDescHandler must run first.",
                map_obj.name,
                map_obj.id,
            )
            return

        config_filename = map_obj.mod_description.config_filename
        map_xml = self._get(f"{map_obj.data_uri}/config/{config_filename}")
        resolved = self._resolve(map_obj, map_xml)
        self._store(map_obj, resolved)

    def _resolve(self, map_obj: Map, map_xml: bytes) -> list[MapCrop]:
        """
        Resolve every crop a map has, from its map.xml and the crop catalogue.

        :param map_obj: The map being processed.
        :param map_xml: Raw bytes of the map's map.xml.
        :return: Resolved MapCrop rows, unsaved.
        """
        parsed_map = MapsXmlParser().parse(map_xml)
        catalogue = self.crop_repository.all()
        by_fruit_type = {crop.fruit_type.upper(): crop for crop in catalogue}
        by_config_path = {crop.config_path: crop for crop in catalogue}

        filenames = self._crop_list(map_obj, parsed_map.fruit_types_path)
        prices = self._map_prices(map_obj, parsed_map.fill_types_path)
        requirements = PrecisionFarmingXmlParser().parse(map_xml)

        resolved: list[MapCrop] = []
        seen_fruit_types: set[str] = set()
        for filename in filenames:
            resolved_entry = self._resolve_entry(map_obj, filename, by_config_path, by_fruit_type)
            if resolved_entry is None:
                continue
            entry, catalogue_crop = resolved_entry
            if entry.fruit_type in seen_fruit_types:
                logger.debug(
                    "[CropsXml-Handler]: Skipped duplicate fruit type '%s' for '%s' (%d).",
                    entry.fruit_type,
                    map_obj.name,
                    map_obj.id,
                )
                continue
            seen_fruit_types.add(entry.fruit_type)
            self._apply_overrides(entry, prices, requirements, catalogue_crop)
            resolved.append(entry)

        self._set_default_crops(resolved, catalogue, seen_fruit_types, prices, requirements)
        return resolved

    def _set_default_crops(
        self,
        resolved: list[MapCrop],
        catalogue: list[Crop],
        seen_fruit_types: set[str],
        prices: dict[str, float],
        requirements: dict[str, PrecisionFarmingCropModel],
    ) -> None:
        """
        Add every crop the map doesn't (re)define, since map fruitTypes
        files may list only their custom crops.

        :param resolved: The map's resolved crops so far, appended to in place.
        :param catalogue: Every catalogue crop.
        :param seen_fruit_types: Upper-case fruit types the map already resolved.
        :param prices: Prices from the map's own fill types, by upper-case fruit_type.
        :param requirements: Precision Farming nitrogen fields from map.xml, by fruit_type.
        """
        for crop in catalogue:
            if crop.fruit_type.upper() in seen_fruit_types:
                continue
            entry = self._from_catalogue(crop, f"{BaseGamePathPrefix.DATA_DIR}{crop.config_path}")
            self._apply_overrides(entry, prices, requirements, crop)
            resolved.append(entry)

    def _fetch(self, map_obj: Map, uri: str, basename: str) -> bytes | None:
        """
        :param map_obj: The map being processed.
        :param uri: Full S3 URI to fetch.
        :param basename: The file's name, for logging.
        :return: Its bytes, or None if missing (logged as a warning).
        """
        content = self._get_optional(uri)
        if content is None:
            logger.warning(
                "[CropsXml-Handler]: '%s' not found for '%s' (%d).",
                basename,
                map_obj.name,
                map_obj.id,
            )
        return content

    def _config_file(self, map_obj: Map, path: str | None) -> bytes | None:
        """
        Fetch a map-authored config file referenced from map.xml (e.g. its own
        fruitTypes or fillTypes list).

        :param map_obj: The map being processed.
        :param path: The path as written in map.xml, or None.
        :return: Its bytes, or None if unset, base-game ($data/), or missing (warned).
        """
        if not path or path.startswith(BaseGamePathPrefix.DATA_DIR):
            return None
        basename = self._basename(path)
        return self._fetch(map_obj, f"{map_obj.data_uri}/config/{basename}", basename)

    def _crop_list(self, map_obj: Map, fruit_types_path: str | None) -> list[str]:
        """
        :param map_obj: The map being processed.
        :param fruit_types_path: map.xml's <fruitTypes filename>, if any.
        :return: Fruit type filenames from the map's own fruitTypes file, as written, or an
            empty list if it has none (the catalogue crops are added afterwards).
        """
        content = self._config_file(map_obj, fruit_types_path)
        return FruitTypesXmlParser().parse(content) if content is not None else []

    def _map_prices(self, map_obj: Map, fill_types_path: str | None) -> dict[str, float]:
        """
        :param map_obj: The map being processed.
        :param fill_types_path: map.xml's <fillTypes filename>, if any.
        :return: Prices from the map's own fill types, by upper-case fruit_type. Empty if the
            map has no fill types file of its own, or it's missing.
        """
        content = self._config_file(map_obj, fill_types_path)
        return FillTypesXmlParser().parse(content) if content is not None else {}

    def _resolve_entry(
        self,
        map_obj: Map,
        filename: str,
        by_config_path: dict[str, Crop],
        by_fruit_type: dict[str, Crop],
    ) -> tuple[MapCrop, Crop | None] | None:
        """
        Resolve a single fruitTypes filename into a MapCrop, with the catalogue
        crop it matches, if any.

        :param map_obj: The map being processed.
        :param filename: A fruitTypes filename, as written, e.g. "$data/foliage/barley/barley.xml"
            or "maps/foliage/rye/rye.xml".
        :param by_config_path: Catalogue crops by config_path.
        :param by_fruit_type: Catalogue crops by upper-case fruit_type.
        :return: (MapCrop, matching catalogue crop or None), or None to skip this filename.
        """
        if filename.startswith(BaseGamePathPrefix.DATA_DIR):
            config_path = filename.removeprefix(BaseGamePathPrefix.DATA_DIR)
            crop = by_config_path.get(config_path)
            if crop is None:
                logger.debug(
                    "[CropsXml-Handler]: Unknown base game crop '%s' for '%s' (%d).",
                    config_path,
                    map_obj.name,
                    map_obj.id,
                )
                return None
            return self._from_catalogue(crop, filename), crop

        basename = self._basename(filename)
        content = self._fetch(map_obj, f"{map_obj.data_uri}/extra/crops/{basename}", basename)
        if content is None:
            return None

        parsed = FoliageXmlParser().parse(content)
        if parsed is None:
            return None

        catalogue_crop = by_fruit_type.get(parsed.fruit_type)
        return self._from_foliage(parsed, filename, catalogue_crop), catalogue_crop

    @staticmethod
    def _from_catalogue(crop: Crop, config_path: str) -> MapCrop:
        """
        :param crop: A catalogue crop, used as-is.
        :param config_path: Its filename as written in the map's fruitTypes file.
        :return: An unsaved MapCrop with origin "base".
        """
        return MapCrop(
            crop_id=crop.id,
            origin=MapCropOrigin.BASE,
            fruit_type=crop.fruit_type,
            name=crop.name,
            config_path=config_path,
            **FoliageCropModel.model_validate(crop).crop_values(),
        )

    @staticmethod
    def _from_foliage(
        parsed: FoliageCropModel, config_path: str, catalogue_crop: Crop | None
    ) -> MapCrop:
        """
        :param parsed: A map-authored foliage XML.
        :param config_path: Its filename as written in the map's fruitTypes file.
        :param catalogue_crop: The catalogue crop with the same fruit_type, if any.
        :return: An unsaved MapCrop with origin "override" or "custom".
        """
        name = catalogue_crop.name if catalogue_crop else label_from_key(parsed.name)
        return MapCrop(
            crop_id=catalogue_crop.id if catalogue_crop else None,
            origin=MapCropOrigin.OVERRIDE if catalogue_crop else MapCropOrigin.CUSTOM,
            fruit_type=parsed.fruit_type,
            name=name,
            config_path=config_path,
            **parsed.crop_values(),
        )

    @staticmethod
    def _apply_overrides(
        entry: MapCrop,
        prices: dict[str, float],
        requirements: dict[str, PrecisionFarmingCropModel],
        catalogue_crop: Crop | None,
    ) -> None:
        """
        Set an entry's price and Precision Farming fields: the map's own data wins,
        then the catalogue crop's, else None.

        :param entry: The MapCrop to fill in, modified in place.
        :param prices: Prices from the map's own fill types, by upper-case fruit_type.
        :param requirements: Precision Farming nitrogen fields from map.xml, by fruit_type.
        :param catalogue_crop: The matching catalogue crop, if any.
        """
        entry.price_per_liter = prices.get(
            entry.fruit_type, catalogue_crop.price_per_liter if catalogue_crop else None
        )

        source = requirements.get(entry.fruit_type) or (
            PrecisionFarmingCropModel.model_validate(catalogue_crop) if catalogue_crop else None
        )
        if source is not None:
            for field, value in source.model_dump(mode="json").items():
                setattr(entry, field, value)

    def _store(self, map_obj: Map, parsed: list[MapCrop], **kwargs) -> None:
        """
        Persist the resolved crops of a map, replacing any existing ones.

        :param map_obj: The parent map.
        :param parsed: The resolved MapCrop rows.
        """
        self.map_crop_repository.set_crops(map_obj.id, parsed)
        logger.debug(
            "[CropsXml-Handler]: Resolved %d crop(s) for '%s' (%d).",
            len(parsed),
            map_obj.name,
            map_obj.id,
        )

    @staticmethod
    def _basename(path: str) -> str:
        """
        :param path: A config path, e.g. "maps/config/fruitTypes.xml".
        :return: Its filename, e.g. "fruitTypes.xml".
        """
        return path.rsplit("/", 1)[-1]
