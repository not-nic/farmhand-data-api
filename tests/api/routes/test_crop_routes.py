"""
Module containing unit tests for the GET /crops routes.
"""

from fastapi import status
from fastapi.testclient import TestClient

from src.api.core.config import settings
from src.api.core.db.models import Crop


class TestGetCrops:
    """
    Tests for GET /crops and GET /crops/{fruit_type}.
    """

    CROPS_URL = f"{settings.API_V1_STR}/crops"

    @staticmethod
    def _crop(fruit_type: str, name: str, **fields) -> Crop:
        return Crop(
            fruit_type=fruit_type,
            name=name,
            config_path=f"foliage/{fruit_type.lower()}/{fruit_type.lower()}.xml",
            yield_liters_per_sqm=0.96,
            seed_liters_per_sqm=0.0265,
            needs_rolling=False,
            root_crop=False,
            planted_in=["September"],
            harvested_in=["June"],
            default_crop=True,
            **fields,
        )

    def test_returns_all_crops_sorted_by_name(self, client: TestClient, db):
        db.add(self._crop("MAIZE", "Corn"))
        db.add(self._crop("BARLEY", "Barley"))
        db.commit()

        response = client.get(self.CROPS_URL)

        assert response.status_code == status.HTTP_200_OK
        names = [crop["name"] for crop in response.json()]
        assert names == ["Barley", "Corn"]

    def test_get_crop_by_fruit_type_ignores_case(self, client: TestClient, db):
        db.add(
            self._crop(
                "BARLEY",
                "Barley",
                color="#897246",
                price_per_liter=0.313,
            )
        )
        db.commit()

        response = client.get(f"{self.CROPS_URL}/barley")

        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["fruit_type"] == "BARLEY"
        assert body["color"] == "#897246"
        assert body["price_per_liter"] == 0.313
        assert body["planted_in"] == ["September"]

    def test_get_unknown_crop_is_404(self, client: TestClient, db):
        response = client.get(f"{self.CROPS_URL}/unknown")

        assert response.status_code == status.HTTP_404_NOT_FOUND
