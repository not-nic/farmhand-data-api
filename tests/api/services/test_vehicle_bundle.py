"""
Module containing unit tests for ingesting a vehicle bundle (built by farmhand-vehicle-scraper)
from the ingest bucket.
"""

import json
from datetime import UTC, datetime
from io import BytesIO
from zipfile import BadZipFile, ZipFile

import pytest

from src.api.core.config import settings
from src.api.core.db.models import Vehicle
from src.api.core.exceptions import VehicleBundleError
from src.api.parsers.xml.vehicles.store_items_parser import StoreItemsXmlParser
from src.api.services.aws.aws_service import AwsService
from src.api.services.vehicles.vehicle_service import VehicleService

STORE_ITEMS = b"<storeItems/>"
L10N = b"<l10n/>"
STORE_CONFIGURATIONS = b"<storeConfigurations/>"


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


@pytest.fixture
def bundle() -> bytes:
    return make_bundle({
        "manifest.json": json.dumps({"format_version": 1, "game_version": "1.4.1"}),
        "storeItems_en.xml": STORE_ITEMS,
        "storeConfigurations_en.xml": STORE_CONFIGURATIONS,
        "l10n_en.xml": L10N,
        "vehicles/fendt/vario700/vario700.xml": "<vehicle/>",
    })


@pytest.fixture
def service(db, mock_s3) -> VehicleService:
    return VehicleService(db)


class TestIngestBundle:
    def test_passes_root_xmls_and_the_bundle_as_archive(self, service, bundle, mocker):
        """
        The store items, l10n and store configurations come from the bundle's root,
        the bundle itself is the vehicles archive.
        """
        ingest = mocker.patch.object(service, "ingest")

        service.ingest_bundle(bundle)

        ingest.assert_called_once_with(STORE_ITEMS, bundle, L10N, STORE_CONFIGURATIONS)

    def test_optional_files_may_be_missing(self, service, mocker):
        ingest = mocker.patch.object(service, "ingest")
        bundle = make_bundle({"storeItems_en.xml": STORE_ITEMS})

        service.ingest_bundle(bundle)

        ingest.assert_called_once_with(STORE_ITEMS, bundle, None, None)

    def test_store_items_are_required(self, service):
        with pytest.raises(VehicleBundleError, match="storeItems"):
            service.ingest_bundle(make_bundle({"l10n_en.xml": L10N}))

    def test_only_root_files_count(self, service):
        """
        A storeItems file inside vehicles/ is not the bundle's store items.
        """
        with pytest.raises(VehicleBundleError, match="storeItems"):
            service.ingest_bundle(make_bundle({"vehicles/storeItems_en.xml": STORE_ITEMS}))

    def test_unsupported_format_version_is_rejected(self, service):
        bundle = make_bundle({
            "manifest.json": json.dumps({"format_version": 2}),
            "storeItems_en.xml": STORE_ITEMS,
        })

        with pytest.raises(VehicleBundleError, match="format_version 2"):
            service.ingest_bundle(bundle)

    def test_not_a_zip(self, service):
        with pytest.raises(BadZipFile):
            service.ingest_bundle(b"not a zip")


class TestBundleFromBucket:
    def test_ingest_from_bucket_reads_the_object(self, service, mock_s3, bundle, mocker):
        client, bucket = mock_s3
        key = f"{VehicleService.BUNDLE_PREFIX}vehicles-1.4.1.zip"
        client.put_object(Bucket=bucket, Key=key, Body=bundle)
        ingest_bundle = mocker.patch.object(service, "ingest_bundle")

        service.ingest_from_bucket(key)

        ingest_bundle.assert_called_once_with(bundle)

    def test_resolve_explicit_key(self, service, mock_s3):
        client, bucket = mock_s3
        key = f"{VehicleService.BUNDLE_PREFIX}vehicles-1.4.1.zip"
        client.put_object(Bucket=bucket, Key=key, Body=b"zip")

        assert service.resolve_bundle_key(key) == key

    def test_resolve_missing_key(self, service, mock_s3):
        with pytest.raises(VehicleBundleError, match="No vehicle bundle at"):
            service.resolve_bundle_key(f"{VehicleService.BUNDLE_PREFIX}missing.zip")

    def test_resolve_defaults_to_the_newest_bundle(self, service, mocker):
        latest = mocker.patch.object(
            service.ingest_bucket, "get_latest_key", return_value="vehicle-bundles/b.zip"
        )

        assert service.resolve_bundle_key() == "vehicle-bundles/b.zip"
        latest.assert_called_once_with(VehicleService.BUNDLE_PREFIX, suffix=".zip")

    def test_resolve_with_no_bundles(self, service, mock_s3):
        with pytest.raises(VehicleBundleError, match="No vehicle bundles"):
            service.resolve_bundle_key()


class TestGetLatestKey:
    def test_returns_the_newest_matching_key(self, mock_s3, mocker):
        """
        Only keys with the suffix count, and the newest wins across pages.
        """
        aws_service = AwsService()
        pages = [
            {"Contents": [
                {"Key": "vehicle-bundles/a.zip", "LastModified": datetime(2026, 1, 1, tzinfo=UTC)},
                {"Key": "vehicle-bundles/notes.txt", "LastModified": datetime(2026, 9, 1, tzinfo=UTC)},
            ]},
            {"Contents": [
                {"Key": "vehicle-bundles/b.zip", "LastModified": datetime(2026, 6, 1, tzinfo=UTC)},
            ]},
        ]
        paginator = mocker.Mock(paginate=mocker.Mock(return_value=pages))
        mocker.patch.object(aws_service.s3, "get_paginator", return_value=paginator)

        assert aws_service.get_latest_key("vehicle-bundles/", suffix=".zip") == "vehicle-bundles/b.zip"

    def test_returns_none_when_empty(self, mock_s3):
        assert AwsService().get_latest_key("vehicle-bundles/") is None


class TestIngestVehicleBundleTask:
    def test_a_bad_bundle_is_logged_and_rolled_back(self, mocker):
        """
        The task runs after the response is sent, so errors are logged instead of raised.
        """
        from src.api.tasks import vehicle_tasks

        session = mocker.MagicMock()
        mocker.patch.object(vehicle_tasks, "db_session").return_value.__enter__.return_value = session
        mocker.patch.object(
            VehicleService, "ingest_from_bucket", side_effect=VehicleBundleError("bad bundle")
        )
        mocker.patch.object(VehicleService, "__init__", return_value=None)
        error = mocker.patch.object(vehicle_tasks.logger, "error")

        vehicle_tasks.ingest_vehicle_bundle("vehicle-bundles/bad.zip")

        session.rollback.assert_called_once()
        assert "bad bundle" in str(error.call_args)


class TestDlcStoreImages:
    """
    DLC vehicles from the FS25_StoreDump mod write "$pdlc/<pack>/..." image paths. Their
    icons must be registered, and stored under the same root "vehicles/" as base game icons.
    """

    PACK = "highlandsFishingPack"
    STORE_ITEMS = f"""<storeItems>
<item name="Sport Boat" brand="Lizard" category="CARS" price="50000" dlcTitle="Highlands Fishing"
      xmlFilename="C:/Steam/Farming Simulator 25/pdlc/{PACK}/vehicles/lizard/boat/boat.xml"/>
</storeItems>"""
    VEHICLE_XML = f"""<vehicle type="boat"><storeData>
<image>$pdlc/{PACK}/vehicles/lizard/boat/store_boat.png</image>
</storeData></vehicle>"""

    def test_dlc_icon_is_registered_under_root_vehicles(self, db, mock_s3):
        client, _ = mock_s3
        client.create_bucket(
            Bucket=settings.AWS_S3_ASSETS_BUCKET_NAME,
            CreateBucketConfiguration={"LocationConstraint": "eu-west-2"},
        )
        bundle = make_bundle({
            "storeItems_en.xml": self.STORE_ITEMS,
            "vehicles/lizard/boat/boat.xml": self.VEHICLE_XML,
            "vehicles/lizard/boat/store_boat.png": b"\x89PNG\r\n\x1a\nimg",
        })

        VehicleService(db).ingest_bundle(bundle)

        vehicle = db.query(Vehicle).one()
        assert vehicle.image == f"pdlc/{self.PACK}/vehicles/lizard/boat/store_boat.png"
        [asset] = vehicle.assets
        key = "vehicles/lizard/boat/store_boat.png"
        assert asset.asset_uri == f"s3://{settings.AWS_S3_ASSETS_BUCKET_NAME}/{key}"
        # Website images are already PNGs, so they skip the conversion job.
        assert asset.is_ingested
        stored = client.get_object(Bucket=settings.AWS_S3_ASSETS_BUCKET_NAME, Key=key)
        assert stored["Body"].read().startswith(b"\x89PNG")


class TestCatalogueScope:
    """
    Trains, their wagons and boats aren't shop vehicles, so they're never ingested.
    """

    STORE_ITEMS = """<storeItems>
<item name="728 Vario" brand="Fendt" category="TRACTORSL" price="250000"
      xmlFilename="data/vehicles/fendt/vario700/vario700.xml"/>
<item name="Grain Wagon" brand="None" category="MISC" price="1"
      xmlFilename="data/vehicles/train/wagonGrainEU/wagonGrainEU.xml"/>
<item name="Sport Boat" brand="Lizard" category="CARS" price="50000" dlcTitle="Highlands Fishing"
      xmlFilename="C:/Steam/Farming Simulator 25/pdlc/fishPack/vehicles/lizard/boatFishing/boatFishing.xml">
  <function>$l10n_function_sportBoat</function>
</item>
<item name="Auger Wagon" brand="Kinze" category="AUGERWAGONS" price="40000"
      xmlFilename="data/vehicles/kinze/augerWagon/augerWagon.xml">
  <function>$l10n_function_augerWagon</function>
</item>
</storeItems>"""

    def test_parser_keeps_precision_farming_but_no_other_mods(self):
        mods = "C:/Users/x/Documents/My Games/FarmingSimulator2025/mods"
        store_items = f"""<storeItems>
<item name="WPS 24 TT" brand="Hawe" isMod="true" dlcTitle="Precision Farming"
      xmlFilename="{mods}/FS25_precisionFarming/vehicles/hawe/wps24TT/wps24TT.xml"/>
<item name="Custom Tractor" brand="Modder" isMod="true"
      xmlFilename="{mods}/FS25_customTractor/vehicles/custom/custom.xml"/>
</storeItems>"""

        [item] = StoreItemsXmlParser().parse(store_items.encode())

        assert item.config_path == "pdlc/precisionFarming/vehicles/hawe/wps24TT/wps24TT.xml"
        assert item.dlc == "Precision Farming"

    def test_parser_drops_trains_wagons_and_boats(self):
        items = StoreItemsXmlParser().parse(self.STORE_ITEMS.encode())

        assert [item.config_path for item in items] == [
            "vehicles/fendt/vario700/vario700.xml",
            "vehicles/kinze/augerWagon/augerWagon.xml",
        ]

    @pytest.mark.parametrize(
        ("config_path", "functions", "expected"),
        [
            ("vehicles/train/locomotiveUS/locomotiveUS.xml", [], True),
            ("pdlc/fishPack/vehicles/train/wagonGrain/wagonGrain.xml", [], True),
            ("pdlc/fishPack/vehicles/lizard/aquacultureVessel/a.xml", ["$l10n_function_aquacultureVessel"], True),
            ("vehicles/kinze/augerWagon/augerWagon.xml", ["$l10n_function_augerWagon"], False),
            ("vehicles/trainer/x/x.xml", [], False),
        ],
    )
    def test_is_excluded(self, config_path, functions, expected):
        assert StoreItemsXmlParser.is_excluded(config_path, functions) is expected
