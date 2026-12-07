"""
Module containing unit tests for the '/data' routes.
"""

from fastapi import status
from fastapi.testclient import TestClient

from src.api.constants import IngestionStatus, XmlHandler
from src.api.core.config import settings
from src.api.core.exceptions import CropBundleError, VehicleBundleError
from src.api.services.crops.crop_service import CropService
from src.api.services.maps.map_ingestion_service import MapIngestionService
from src.api.services.vehicles.vehicle_service import VehicleService


class TestDataRoutes:
    """
    Tests for the '/data' reingest and vehicle ingest routes.
    """

    REINGEST_MAP_URL = f"{settings.API_V1_STR}/data/reingest/1"
    REINGEST_ALL_URL = f"{settings.API_V1_STR}/data/reingest"
    INGEST_VEHICLES_URL = f"{settings.API_V1_STR}/data/vehicles/ingest"
    INGEST_CROPS_URL = f"{settings.API_V1_STR}/data/crops/ingest"

    def test_reingest_map_with_handlers_and_extracted_stage(self, client: TestClient, mocker, db):
        """
        A single-map reingest with stage=EXTRACTED and a handlers filter
        should be accepted and pass the handlers through to the service.
        """
        mock_reingest_map = mocker.patch.object(MapIngestionService, "reingest_map")

        response = client.post(
            self.REINGEST_MAP_URL,
            params={"stage": IngestionStatus.EXTRACTED.value, "handlers": "vehicles"},
        )

        assert response.status_code == status.HTTP_202_ACCEPTED
        assert "handlers: vehicles" in response.json()["message"]
        mock_reingest_map.assert_called_once_with(
            1, IngestionStatus.EXTRACTED, [XmlHandler.VEHICLES]
        )

    def test_reingest_all_maps_with_handlers_and_extracted_stage(
        self, client: TestClient, mocker, db
    ):
        """
        The all-maps reingest with stage=EXTRACTED and a handlers filter
        should be accepted and pass the handlers through to the service.
        """
        mock_reingest_all_maps = mocker.patch.object(MapIngestionService, "reingest_all_maps")

        response = client.post(
            self.REINGEST_ALL_URL,
            params={"stage": IngestionStatus.EXTRACTED.value, "handlers": "vehicles"},
        )

        assert response.status_code == status.HTTP_202_ACCEPTED
        assert "handlers: vehicles" in response.json()["message"]
        mock_reingest_all_maps.assert_called_once_with(
            IngestionStatus.EXTRACTED, [XmlHandler.VEHICLES]
        )

    def test_reingest_map_with_handlers_requires_extracted_stage(
        self, client: TestClient, mocker, db
    ):
        """
        Supplying handlers with a stage other than EXTRACTED should be
        rejected with a 400 before the background task is scheduled.
        """
        mock_reingest_map = mocker.patch.object(MapIngestionService, "reingest_map")

        response = client.post(
            self.REINGEST_MAP_URL,
            params={"stage": IngestionStatus.PENDING.value, "handlers": "vehicles"},
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json()["detail"] == (
            "Handlers can only be selected when reingesting from stage 'EXTRACTED'."
        )
        mock_reingest_map.assert_not_called()

    def test_reingest_all_maps_with_handlers_requires_extracted_stage(
        self, client: TestClient, mocker, db
    ):
        """
        Supplying handlers with a stage other than EXTRACTED should be
        rejected with a 400 before the background task is scheduled.
        """
        mock_reingest_all_maps = mocker.patch.object(MapIngestionService, "reingest_all_maps")

        response = client.post(
            self.REINGEST_ALL_URL,
            params={"stage": IngestionStatus.PENDING.value, "handlers": "vehicles"},
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json()["detail"] == (
            "Handlers can only be selected when reingesting from stage 'EXTRACTED'."
        )
        mock_reingest_all_maps.assert_not_called()

    def test_reingest_map_with_unknown_handler_is_rejected(self, client: TestClient, mocker, db):
        """
        An unknown handler value should fail FastAPI's enum validation
        with a 422, before reaching the route body.
        """
        mock_reingest_map = mocker.patch.object(MapIngestionService, "reingest_map")

        response = client.post(
            self.REINGEST_MAP_URL,
            params={"stage": IngestionStatus.EXTRACTED.value, "handlers": "unknown"},
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        mock_reingest_map.assert_not_called()

    def test_reingest_map_without_handlers_is_unchanged(self, client: TestClient, mocker, db):
        """
        Omitting 'handlers' entirely should preserve existing behaviour and
        call the service with handlers=None.
        """
        mock_reingest_map = mocker.patch.object(MapIngestionService, "reingest_map")

        response = client.post(
            self.REINGEST_MAP_URL, params={"stage": IngestionStatus.PENDING.value}
        )

        assert response.status_code == status.HTTP_202_ACCEPTED
        assert "handlers" not in response.json()["message"]
        mock_reingest_map.assert_called_once_with(1, IngestionStatus.PENDING, None)

    def test_reingest_all_maps_without_handlers_is_unchanged(self, client: TestClient, mocker, db):
        """
        Omitting 'handlers' entirely should preserve existing behaviour and
        call the service with handlers=None.
        """
        mock_reingest_all_maps = mocker.patch.object(MapIngestionService, "reingest_all_maps")

        response = client.post(
            self.REINGEST_ALL_URL, params={"stage": IngestionStatus.PENDING.value}
        )

        assert response.status_code == status.HTTP_202_ACCEPTED
        assert "handlers" not in response.json()["message"]
        mock_reingest_all_maps.assert_called_once_with(IngestionStatus.PENDING, None)

    def test_ingest_vehicles_runs_in_the_background(self, client: TestClient, mocker, db):
        key = "vehicle-bundles/vehicles-1.4.1.zip"
        mocker.patch.object(VehicleService, "resolve_bundle_key", return_value=key)
        task = mocker.patch("src.api.routes.data_routes.ingest_vehicle_bundle")

        response = client.post(self.INGEST_VEHICLES_URL, params={"key": key})

        assert response.status_code == status.HTTP_202_ACCEPTED
        assert response.json()["key"] == key
        task.assert_called_once_with(key)

    def test_ingest_vehicles_defaults_to_the_newest_bundle(self, client: TestClient, mocker, db):
        resolve = mocker.patch.object(
            VehicleService, "resolve_bundle_key", return_value="vehicle-bundles/newest.zip"
        )
        task = mocker.patch("src.api.routes.data_routes.ingest_vehicle_bundle")

        response = client.post(self.INGEST_VEHICLES_URL)

        assert response.status_code == status.HTTP_202_ACCEPTED
        resolve.assert_called_once_with(None)
        task.assert_called_once_with("vehicle-bundles/newest.zip")

    def test_ingest_vehicles_missing_bundle_is_404(self, client: TestClient, mocker, db):
        mocker.patch.object(
            VehicleService, "resolve_bundle_key", side_effect=VehicleBundleError("No bundle")
        )
        task = mocker.patch("src.api.routes.data_routes.ingest_vehicle_bundle")

        response = client.post(
            self.INGEST_VEHICLES_URL, params={"key": "vehicle-bundles/missing.zip"}
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        task.assert_not_called()

    def test_ingest_vehicles_key_must_be_a_zip(self, client: TestClient, db):
        response = client.post(
            self.INGEST_VEHICLES_URL, params={"key": "vehicle-bundles/storeItems_en.xml"}
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_ingest_crops_runs_in_the_background(self, client: TestClient, mocker, db):
        key = "crop-bundles/crops-1.25.1.0.zip"
        mocker.patch.object(CropService, "resolve_bundle_key", return_value=key)
        task = mocker.patch("src.api.routes.data_routes.ingest_crop_bundle")

        response = client.post(self.INGEST_CROPS_URL, params={"key": key})

        assert response.status_code == status.HTTP_202_ACCEPTED
        assert response.json()["key"] == key
        task.assert_called_once_with(key)

    def test_ingest_crops_defaults_to_the_newest_bundle(self, client: TestClient, mocker, db):
        resolve = mocker.patch.object(
            CropService, "resolve_bundle_key", return_value="crop-bundles/newest.zip"
        )
        task = mocker.patch("src.api.routes.data_routes.ingest_crop_bundle")

        response = client.post(self.INGEST_CROPS_URL)

        assert response.status_code == status.HTTP_202_ACCEPTED
        resolve.assert_called_once_with(None)
        task.assert_called_once_with("crop-bundles/newest.zip")

    def test_ingest_crops_missing_bundle_is_404(self, client: TestClient, mocker, db):
        mocker.patch.object(
            CropService, "resolve_bundle_key", side_effect=CropBundleError("No bundle")
        )
        task = mocker.patch("src.api.routes.data_routes.ingest_crop_bundle")

        response = client.post(self.INGEST_CROPS_URL, params={"key": "crop-bundles/missing.zip"})

        assert response.status_code == status.HTTP_404_NOT_FOUND
        task.assert_not_called()

    def test_ingest_crops_key_must_be_a_zip(self, client: TestClient, db):
        response = client.post(self.INGEST_CROPS_URL, params={"key": "crop-bundles/l10n_en.xml"})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
