"""
Crop Service Module used for CRUD access to Farming Simulator crops, and for
ingesting the crop catalogue from a crop bundle in the ingest bucket.
"""

import json
from dataclasses import dataclass
from io import BytesIO
from xml.etree.ElementTree import ParseError
from zipfile import ZipFile

from botocore.exceptions import ClientError
from sqlalchemy.orm import Session

from src.api.constants import BaseGamePathPrefix
from src.api.core.config import settings
from src.api.core.db.models import Crop
from src.api.core.exceptions import CropBundleError
from src.api.core.logger import logger
from src.api.core.repositories import CropRepository
from src.api.core.schema.crops import (
    CropIngestResult,
    FoliageCropModel,
    PrecisionFarmingCropModel,
)
from src.api.parsers.xml.crops.fill_types_parser import FillTypesXmlParser
from src.api.parsers.xml.crops.foliage_parser import FoliageXmlParser
from src.api.parsers.xml.crops.fruit_types_parser import FruitTypesXmlParser
from src.api.parsers.xml.crops.loaded_fruit_types_parser import LoadedFruitTypesXmlParser
from src.api.parsers.xml.crops.precision_farming_parser import PrecisionFarmingXmlParser
from src.api.parsers.xml.l10n_parser import L10n, L10nXmlParser
from src.api.services.aws.aws_service import AwsService


@dataclass
class _BundleContents:
    """
    A crop bundle's foliage XMLs, by path, and its parsed shared files.
    """

    game_version: str | None
    foliage: dict[str, bytes]
    prices: dict[str, float]
    default_paths: set[str]
    requirements: dict[str, PrecisionFarmingCropModel]
    texts: L10n
    loaded_fruit_types: set[str]


class CropService:
    """
    Crop Service used for reading crops and ingesting the crop catalogue into the database.
    """

    # Bundles built by the host-side crop scraper are uploaded here, in the resources bucket.
    BUNDLE_PREFIX = "crop-bundles/"
    # Must match the scraper's manifest format_version.
    BUNDLE_FORMAT_VERSION = 1

    def __init__(self, db: Session, resources_bucket: AwsService | None = None):
        """
        Constructor for the crop service.
        :param db: Database Session.
        :param resources_bucket: AWS service for the resources bucket, holds crop bundles.
        """
        self.crop_repository = CropRepository(db)
        self.resources_bucket = resources_bucket or AwsService(
            bucket_name=settings.AWS_S3_RESOURCES_BUCKET_NAME
        )

    def get_crops(self) -> list[Crop]:
        """
        :return: Every crop, ordered by name.
        """
        return self.crop_repository.all()

    def get_crop(self, fruit_type: str) -> Crop | None:
        """
        :param fruit_type: A fruit type, ignoring case, e.g. "barley".
        :return: (Optional) the crop if it exists.
        """
        return self.crop_repository.get_by_fruit_type(fruit_type)

    def resolve_bundle_key(self, key: str | None = None) -> str:
        """
        Find the bundle to ingest, checking that it exists.
        :param key: An object key in the ingest bucket, or None for the newest bundle
            under BUNDLE_PREFIX.
        :return: The bundle's key.
        :raises CropBundleError: If there is no such bundle.
        """
        if key is None:
            key = self.resources_bucket.get_latest_key(self.BUNDLE_PREFIX, suffix=".zip")
            if key is None:
                raise CropBundleError(f"No crop bundles under '{self.BUNDLE_PREFIX}'.")
            return key

        try:
            self.resources_bucket.get_object_size(key)
        except ClientError:
            raise CropBundleError(f"No crop bundle at '{key}'.") from None
        return key

    def ingest_from_bucket(self, key: str) -> CropIngestResult:
        """
        Download a crop bundle from the ingest bucket and ingest it.
        :param key: The bundle's object key.
        :return: A summary of the ingest.
        """
        logger.debug("[CropService]: Ingesting crop bundle '%s'.", key)
        return self.ingest_bundle(self.resources_bucket.get_object(key))

    def ingest_bundle(self, bundle: bytes) -> CropIngestResult:
        """
        Ingest a crop bundle. Crops are upserted by fruit_type; crops absent from the
        bundle are left untouched.

        :param bundle: Raw bytes of the bundle .zip.
        :return: A summary of the ingest.
        :raises CropBundleError: If the bundle is an unsupported format, or has no
            maps_fillTypes.xml or foliage XML files.
        :raises BadZipFile: If the bundle is not a valid zip.
        """
        with ZipFile(BytesIO(bundle)) as zf:
            contents = self._read_bundle(zf)
        result = self._upsert_crops(contents)
        logger.debug("[CropService]: Ingested crop catalogue: %s", result.model_dump())
        return result

    def _read_bundle(self, zf: ZipFile) -> _BundleContents:
        """
        :param zf: The open bundle.
        :return: The bundle's foliage XMLs and its parsed shared files.
        :raises CropBundleError: If the bundle is an unsupported format, or has no
            maps_fillTypes.xml or foliage XML files.
        """
        names = zf.namelist()
        game_version = self._check_manifest(zf, names)

        fill_types_name = self._find(names, "maps/maps_fillTypes.xml")
        if fill_types_name is None:
            raise CropBundleError("Crop bundle has no maps/maps_fillTypes.xml.")
        foliage = {
            name: zf.read(name)
            for name in sorted(names)
            if name.startswith("foliage/") and name.lower().endswith(".xml")
        }
        if not foliage:
            raise CropBundleError("Crop bundle has no foliage/ XML files.")

        fruit_types_name = self._find(names, "maps/maps_fruitTypes.xml")
        pf_name = self._find(names, "PrecisionFarming.xml")
        loaded_name = self._find(names, "loadedFruitTypes.xml")
        if loaded_name is None:
            raise CropBundleError("Crop bundle has no loadedFruitTypes.xml.")
        l10n_name = next(
            (n for n in names if "/" not in n and n.startswith("l10n_") and n.endswith(".xml")),
            None,
        )
        return _BundleContents(
            game_version=game_version,
            foliage=foliage,
            prices=FillTypesXmlParser().parse(zf.read(fill_types_name)),
            default_paths={
                path.removeprefix(BaseGamePathPrefix.DATA_DIR)
                for path in FruitTypesXmlParser().parse(zf.read(fruit_types_name))
            }
            if fruit_types_name
            else set(),
            requirements=PrecisionFarmingXmlParser().parse(zf.read(pf_name)) if pf_name else {},
            texts=L10nXmlParser().parse(zf.read(l10n_name)) if l10n_name else L10n(),
            loaded_fruit_types=LoadedFruitTypesXmlParser().parse(zf.read(loaded_name)),
        )

    def _check_manifest(self, zf: ZipFile, names: list[str]) -> str | None:
        """
        :param zf: The open bundle.
        :param names: The bundle's entry names.
        :return: The manifest's game version, or None if there is no manifest.
        :raises CropBundleError: If the manifest's format_version isn't supported.
        """
        if "manifest.json" not in names:
            return None
        manifest = json.loads(zf.read("manifest.json"))
        version = manifest.get("format_version")
        if version != self.BUNDLE_FORMAT_VERSION:
            raise CropBundleError(f"Unsupported crop bundle format_version {version}.")
        return manifest.get("game_version")

    def _upsert_crops(self, contents: _BundleContents) -> CropIngestResult:
        """
        Upsert every crop the game loads, and remove any it doesn't, in one transaction.
        :param contents: The bundle's foliage XMLs and parsed shared files.
        :return: A summary of the ingest.
        """
        result = CropIngestResult(game_version=contents.game_version)
        crops: list[Crop] = []
        not_loaded: list[str] = []
        for config_path, content in contents.foliage.items():
            try:
                parsed = FoliageXmlParser().parse(content)
            except ParseError as exc:
                result.xml_failures += 1
                logger.warning("[CropService]: Failed to parse '%s': %s", config_path, exc)
                continue
            if parsed is None:
                continue
            if parsed.fruit_type not in contents.loaded_fruit_types:
                not_loaded.append(parsed.fruit_type)
                continue

            crop = self._to_crop(parsed, config_path, contents)
            if crop.price_per_liter is None:
                result.missing_prices.append(crop.fruit_type)
            crops.append(crop)

        if not_loaded:
            logger.debug("[CropService]: Skipped crops the game doesn't load: %s", not_loaded)
        self.crop_repository.delete_by_fruit_types(not_loaded)
        self.crop_repository.upsert_all(crops)
        result.crops_upserted = len(crops)
        return result

    def _to_crop(
        self, parsed: FoliageCropModel, config_path: str, contents: _BundleContents
    ) -> Crop:
        """
        :param parsed: The parsed foliage XML.
        :param config_path: The foliage XML's path in the bundle.
        :param contents: The bundle's parsed shared files.
        :return: An unsaved crop combining the foliage XML with its price, Precision
            Farming values and display name.
        """
        requirement = contents.requirements.get(parsed.fruit_type) or PrecisionFarmingCropModel()
        return Crop(
            fruit_type=parsed.fruit_type,
            name=contents.texts.fill_type(parsed.fruit_type),
            config_path=config_path,
            default_crop=config_path in contents.default_paths,
            price_per_liter=contents.prices.get(parsed.fruit_type),
            **parsed.crop_values(),
            **requirement.model_dump(mode="json"),
        )

    @staticmethod
    def _find(names: list[str], suffix: str) -> str | None:
        """
        :param names: A zip archive's entry names.
        :param suffix: The entry suffix to find, e.g. "maps/maps_fillTypes.xml".
        :return: The first matching entry name, or None.
        """
        return next((name for name in names if name.endswith(suffix)), None)
