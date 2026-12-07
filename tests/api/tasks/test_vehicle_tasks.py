"""
Module containing unit tests for the vehicle background tasks.
"""

from src.api.core.exceptions import VehicleBundleError
from src.api.services.vehicles.vehicle_service import VehicleService
from src.api.tasks import vehicle_tasks


class TestVehicleTasks:
    """
    Tests for the vehicle background tasks.
    """

    def test_a_bad_bundle_is_logged_and_rolled_back(self, mocker):
        """
        The task runs after the response is sent, so errors are logged instead of raised.
        """
        session = mocker.MagicMock()
        mocker.patch.object(
            vehicle_tasks, "db_session"
        ).return_value.__enter__.return_value = session
        mocker.patch.object(
            VehicleService, "ingest_from_bucket", side_effect=VehicleBundleError("bad bundle")
        )
        mocker.patch.object(VehicleService, "__init__", return_value=None)
        error = mocker.patch.object(vehicle_tasks.logger, "error")

        vehicle_tasks.ingest_vehicle_bundle("vehicle-bundles/bad.zip")

        session.rollback.assert_called_once()
        assert "bad bundle" in str(error.call_args)
