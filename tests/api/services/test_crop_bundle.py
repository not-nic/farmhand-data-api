"""
Module containing unit tests for ingesting a crop bundle from the resources bucket.
"""

import json
from io import BytesIO
from zipfile import BadZipFile, ZipFile

import pytest

from src.api.constants import SoilType
from src.api.core.config import settings
from src.api.core.db.models import Crop
from src.api.core.exceptions import CropBundleError
from src.api.services.crops.crop_service import CropService
from tests.crop_xml import (
    BARLEY,
    DECO,
    FILL_TYPES,
    FRUIT_TYPES,
    GRAPE,
    L10N,
    LAWN,
    LOADED_FRUIT_TYPES,
    MAIZE,
    POTATO,
    PRECISION_FARMING,
)


def make_bundle(files: dict[str, bytes | str]) -> bytes:
    """
    :param files: Zip entry names and their content.
    :return: The zip's bytes.
    """
    buffer = BytesIO()
    with ZipFile(buffer, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buffer.getvalue()


def _entries(bundle: bytes) -> list[tuple[str, bytes]]:
    """
    :param bundle: A zip's bytes.
    :return: Its entry names and content.
    """
    with ZipFile(BytesIO(bundle)) as zf:
        return [(name, zf.read(name)) for name in zf.namelist()]


@pytest.fixture
def bundle() -> bytes:
    return make_bundle(
        {
            "manifest.json": json.dumps({"format_version": 1, "game_version": "1.25.1.0"}),
            "maps/maps_fillTypes.xml": FILL_TYPES,
            "maps/maps_fruitTypes.xml": FRUIT_TYPES,
            "loadedFruitTypes.xml": LOADED_FRUIT_TYPES,
            "PrecisionFarming.xml": PRECISION_FARMING,
            "l10n_en.xml": L10N,
            "foliage/barley/barley.xml": BARLEY,
            "foliage/maize/maize.xml": MAIZE,
            "foliage/potato/potato.xml": POTATO,
            "foliage/grape/grape.xml": GRAPE,
            "foliage/lawn/lawn.xml": LAWN,
            "foliage/decoBush/deco.xml": DECO,
        }
    )


@pytest.fixture
def service(db, mock_s3) -> CropService:
    return CropService(db)


class TestCropBundle:
    """
    Tests for ingesting a crop bundle with CropService.
    """

    def test_ingest_creates_crops_from_foliage_xml(self, service, db, bundle):
        result = service.ingest_bundle(bundle)

        assert result.crops_upserted == 4
        assert result.xml_failures == 0
        assert result.missing_prices == []
        assert result.game_version == "1.25.1.0"

        crops = {c.fruit_type: c for c in db.query(Crop).all()}
        assert set(crops) == {"BARLEY", "MAIZE", "POTATO", "GRAPE"}

        barley = crops["BARLEY"]
        assert barley.name == "Barley"
        assert barley.config_path == "foliage/barley/barley.xml"
        assert barley.price_per_liter == 0.313
        assert barley.default_crop is True
        assert barley.nitrogen_targets == {
            SoilType.LOAMY_SAND: 120.0,
            SoilType.SANDY_LOAM: 140.0,
            SoilType.LOAM: 180.0,
            SoilType.SILTY_CLAY: 120.0,
        }
        assert barley.yield_potential[SoilType.LOAM] == 1.25
        assert barley.nitrogen_per_kg_ha == 180.0

        grape = crops["GRAPE"]
        assert grape.default_crop is False

    def test_crops_the_game_does_not_load_are_skipped_and_removed(self, service, db, bundle):
        service.ingest_bundle(bundle)
        without_maize = make_bundle(
            {
                **dict(_entries(bundle)),
                "loadedFruitTypes.xml": b"""<fruitTypes>
<fruitType name="BARLEY" shownOnMap="true"/>
<fruitType name="POTATO" shownOnMap="true"/>
<fruitType name="GRAPE" shownOnMap="true"/>
<fruitType name="MAIZE" shownOnMap="false"/>
</fruitTypes>""",
            }
        )

        result = service.ingest_bundle(without_maize)

        assert result.crops_upserted == 3
        assert {c.fruit_type for c in db.query(Crop).all()} == {"BARLEY", "POTATO", "GRAPE"}

    def test_loaded_fruit_types_are_required(self, service, bundle):
        trimmed = make_bundle(
            {name: content for name, content in _entries(bundle) if name != "loadedFruitTypes.xml"}
        )

        with pytest.raises(CropBundleError, match="loadedFruitTypes"):
            service.ingest_bundle(trimmed)

    def test_crops_without_a_price_are_recorded_as_missing(self, service):
        trimmed = make_bundle(
            {
                "maps/maps_fillTypes.xml": b"<map><fillTypes/></map>",
                "loadedFruitTypes.xml": LOADED_FRUIT_TYPES,
                "foliage/barley/barley.xml": BARLEY,
            }
        )

        result = service.ingest_bundle(trimmed)

        assert result.missing_prices == ["BARLEY"]

    def test_crop_without_precision_farming_has_no_nitrogen_data(self, service, db):
        bundle_without_pf = make_bundle(
            {
                "maps/maps_fillTypes.xml": FILL_TYPES,
                "loadedFruitTypes.xml": LOADED_FRUIT_TYPES,
                "foliage/barley/barley.xml": BARLEY,
            }
        )

        service.ingest_bundle(bundle_without_pf)

        barley = db.query(Crop).filter(Crop.fruit_type == "BARLEY").one()
        assert barley.nitrogen_targets is None
        assert barley.yield_potential is None
        assert barley.nitrogen_per_kg_ha is None

    def test_lawn_and_decorative_foliage_are_skipped(self, service, db, bundle):
        service.ingest_bundle(bundle)

        assert db.query(Crop).filter(Crop.fruit_type.in_(["LAWN", "DECO"])).count() == 0

    def test_upsert_is_idempotent(self, service, db, bundle):
        service.ingest_bundle(bundle)
        service.ingest_bundle(bundle)

        assert db.query(Crop).count() == 4

    def test_crops_absent_from_a_later_bundle_are_kept(self, service, db, bundle):
        service.ingest_bundle(bundle)

        later = make_bundle(
            {
                "maps/maps_fillTypes.xml": FILL_TYPES,
                "loadedFruitTypes.xml": LOADED_FRUIT_TYPES,
                "foliage/barley/barley.xml": BARLEY,
            }
        )
        service.ingest_bundle(later)

        assert db.query(Crop).count() == 4

    def test_fill_types_are_required(self, service):
        with pytest.raises(CropBundleError, match="maps_fillTypes"):
            service.ingest_bundle(make_bundle({"foliage/barley/barley.xml": BARLEY}))

    def test_foliage_files_are_required(self, service):
        with pytest.raises(CropBundleError, match="foliage"):
            service.ingest_bundle(make_bundle({"maps/maps_fillTypes.xml": FILL_TYPES}))

    def test_unsupported_format_version_is_rejected(self, service):
        bundle = make_bundle(
            {
                "manifest.json": json.dumps({"format_version": 2}),
                "maps/maps_fillTypes.xml": FILL_TYPES,
                "foliage/barley/barley.xml": BARLEY,
            }
        )

        with pytest.raises(CropBundleError, match="format_version 2"):
            service.ingest_bundle(bundle)

    def test_not_a_zip(self, service):
        with pytest.raises(BadZipFile):
            service.ingest_bundle(b"not a zip")

    def test_ingest_from_bucket_reads_the_object(self, service, mock_s3, bundle, mocker):
        client, _ = mock_s3
        bucket = settings.AWS_S3_RESOURCES_BUCKET_NAME
        key = f"{CropService.BUNDLE_PREFIX}crops-1.25.1.0.zip"
        client.put_object(Bucket=bucket, Key=key, Body=bundle)
        ingest_bundle = mocker.patch.object(service, "ingest_bundle")

        service.ingest_from_bucket(key)

        ingest_bundle.assert_called_once_with(bundle)

    def test_resolve_explicit_key(self, service, mock_s3):
        client, _ = mock_s3
        bucket = settings.AWS_S3_RESOURCES_BUCKET_NAME
        key = f"{CropService.BUNDLE_PREFIX}crops-1.25.1.0.zip"
        client.put_object(Bucket=bucket, Key=key, Body=b"zip")

        assert service.resolve_bundle_key(key) == key

    def test_resolve_missing_key(self, service, mock_s3):
        with pytest.raises(CropBundleError, match="No crop bundle at"):
            service.resolve_bundle_key(f"{CropService.BUNDLE_PREFIX}missing.zip")

    def test_resolve_defaults_to_the_newest_bundle(self, service, mocker):
        latest = mocker.patch.object(
            service.resources_bucket, "get_latest_key", return_value="crop-bundles/b.zip"
        )

        assert service.resolve_bundle_key() == "crop-bundles/b.zip"
        latest.assert_called_once_with(CropService.BUNDLE_PREFIX, suffix=".zip")

    def test_resolve_with_no_bundles(self, service, mock_s3):
        with pytest.raises(CropBundleError, match="No crop bundles"):
            service.resolve_bundle_key()
