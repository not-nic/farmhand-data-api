"""
Module containing unit tests for ingesting a vehicle bundle (built by farmhand-vehicle-scraper)
from the resources bucket.
"""

import json
from io import BytesIO
from zipfile import BadZipFile, ZipFile

import pytest

from src.api.core.config import settings
from src.api.core.db.models import Vehicle
from src.api.core.exceptions import VehicleBundleError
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
    return make_bundle(
        {
            "manifest.json": json.dumps({"format_version": 1, "game_version": "1.4.1"}),
            "storeItems_en.xml": STORE_ITEMS,
            "storeConfigurations_en.xml": STORE_CONFIGURATIONS,
            "l10n_en.xml": L10N,
            "vehicles/fendt/vario700/vario700.xml": "<vehicle/>",
        }
    )


@pytest.fixture
def service(db, mock_s3) -> VehicleService:
    return VehicleService(db)


class TestVehicleBundle:
    """
    Tests for ingesting a vehicle bundle with VehicleService.
    """

    DLC_PACK = "highlandsFishingPack"
    DLC_STORE_ITEMS = f"""<storeItems>
<item name="Sport Boat" brand="Lizard" category="CARS" price="50000" dlcTitle="Highlands Fishing"
      xmlFilename="C:/Steam/Farming Simulator 25/pdlc/{DLC_PACK}/vehicles/lizard/boat/boat.xml"/>
</storeItems>"""
    DLC_VEHICLE_XML = f"""<vehicle type="boat"><storeData>
<image>$pdlc/{DLC_PACK}/vehicles/lizard/boat/store_boat.png</image>
</storeData></vehicle>"""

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
        bundle = make_bundle(
            {
                "manifest.json": json.dumps({"format_version": 2}),
                "storeItems_en.xml": STORE_ITEMS,
            }
        )

        with pytest.raises(VehicleBundleError, match="format_version 2"):
            service.ingest_bundle(bundle)

    def test_not_a_zip(self, service):
        with pytest.raises(BadZipFile):
            service.ingest_bundle(b"not a zip")

    def test_ingest_from_bucket_reads_the_object(self, service, mock_s3, bundle, mocker):
        client, _ = mock_s3
        bucket = settings.AWS_S3_RESOURCES_BUCKET_NAME
        key = f"{VehicleService.BUNDLE_PREFIX}vehicles-1.4.1.zip"
        client.put_object(Bucket=bucket, Key=key, Body=bundle)
        ingest_bundle = mocker.patch.object(service, "ingest_bundle")

        service.ingest_from_bucket(key)

        ingest_bundle.assert_called_once_with(bundle)

    def test_resolve_explicit_key(self, service, mock_s3):
        client, _ = mock_s3
        bucket = settings.AWS_S3_RESOURCES_BUCKET_NAME
        key = f"{VehicleService.BUNDLE_PREFIX}vehicles-1.4.1.zip"
        client.put_object(Bucket=bucket, Key=key, Body=b"zip")

        assert service.resolve_bundle_key(key) == key

    def test_resolve_missing_key(self, service, mock_s3):
        with pytest.raises(VehicleBundleError, match="No vehicle bundle at"):
            service.resolve_bundle_key(f"{VehicleService.BUNDLE_PREFIX}missing.zip")

    def test_resolve_defaults_to_the_newest_bundle(self, service, mocker):
        latest = mocker.patch.object(
            service.resources_bucket, "get_latest_key", return_value="vehicle-bundles/b.zip"
        )

        assert service.resolve_bundle_key() == "vehicle-bundles/b.zip"
        latest.assert_called_once_with(VehicleService.BUNDLE_PREFIX, suffix=".zip")

    def test_resolve_with_no_bundles(self, service, mock_s3):
        with pytest.raises(VehicleBundleError, match="No vehicle bundles"):
            service.resolve_bundle_key()

    def test_dlc_icon_is_registered_under_root_vehicles(self, db, mock_s3):
        """
        DLC store images ("$pdlc/<pack>/...") are stored under the root "vehicles/" path.
        """
        client, _ = mock_s3
        client.create_bucket(
            Bucket=settings.AWS_S3_ASSETS_BUCKET_NAME,
            CreateBucketConfiguration={"LocationConstraint": "eu-west-2"},
        )
        bundle = make_bundle(
            {
                "storeItems_en.xml": self.DLC_STORE_ITEMS,
                "vehicles/lizard/boat/boat.xml": self.DLC_VEHICLE_XML,
                "vehicles/lizard/boat/store_boat.png": b"\x89PNG\r\n\x1a\nimg",
            }
        )

        VehicleService(db).ingest_bundle(bundle)

        vehicle = db.query(Vehicle).one()
        assert vehicle.image == f"pdlc/{self.DLC_PACK}/vehicles/lizard/boat/store_boat.png"
        assert len(vehicle.assets) == 1
        asset = vehicle.assets[0]
        key = "vehicles/lizard/boat/store_boat.png"
        assert asset.asset_uri == f"s3://{settings.AWS_S3_ASSETS_BUCKET_NAME}/{key}"
        # Website images are already PNGs, so they skip the conversion job.
        assert asset.is_ingested
        stored = client.get_object(Bucket=settings.AWS_S3_ASSETS_BUCKET_NAME, Key=key)
        assert stored["Body"].read().startswith(b"\x89PNG")
