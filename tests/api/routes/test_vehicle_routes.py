"""
Module containing unit tests for the GET /vehicles/categories route,
including that it does not collide with GET /vehicles/{id}.
"""

from fastapi import status
from fastapi.testclient import TestClient

from src.api.constants import AssetType, VehicleCategory
from src.api.core.config import settings
from src.api.core.db.models import Asset, Vehicle


class TestGetVehicleCategories:
    """
    Tests for GET /vehicles/categories.
    """

    CATEGORIES_URL = f"{settings.API_V1_STR}/vehicles/categories"
    VEHICLES_URL = f"{settings.API_V1_STR}/vehicles"

    def test_returns_sorted_category_slugs_and_labels(self, client: TestClient, db):
        """
        Every category should be returned, sorted by label, without needing any vehicles
        ingested. Empty categories have a count of 0 and no image.
        """
        response = client.get(self.CATEGORIES_URL)

        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        expected = sorted(
            (
                {"slug": category.slug, "label": category.value, "count": 0, "image": None}
                for category in VehicleCategory
            ),
            key=lambda category: category["label"],
        )
        assert body == expected
        assert {
            "slug": "medium_tractors",
            "label": "Medium Tractors",
            "count": 0,
            "image": None,
        } in body

    def test_counts_vehicles_and_previews_the_most_expensive_with_an_icon(
        self, client: TestClient, db
    ):
        """
        The preview is the icon of the category's most expensive vehicle that has an
        ingested icon. Pricier vehicles without one are skipped, and every vehicle counts.
        """

        def vehicle(name: str, price: int | None, icon: str | None, *, ingested: bool = True):
            row = Vehicle(
                config_path=f"vehicles/{name}.xml", name=name, category="TRACTORSM", price=price
            )
            db.add(row)
            db.flush()
            if icon:
                db.add(
                    Asset(
                        vehicle_id=row.id,
                        asset_type=AssetType.ICON,
                        filename=f"{name}.dds",
                        asset_uri=icon,
                        is_ingested=ingested,
                    )
                )

        vehicle("cheap", 50_000, "s3://assets/cheap.png")
        vehicle("pricey", 150_000, "s3://assets/pricey.png")
        vehicle("priciest_no_icon", 300_000, None)
        vehicle("priciest_pending", 250_000, "s3://assets/pending.png", ingested=False)
        vehicle("unpriced", None, "s3://assets/unpriced.png")
        db.add(Vehicle(config_path="vehicles/combine.xml", name="combine", category="HARVESTERS"))
        db.commit()

        categories = {c["slug"]: c for c in client.get(self.CATEGORIES_URL).json()}
        tractors = categories[VehicleCategory.TRACTORSM.slug]

        assert tractors["count"] == 5
        assert tractors["image"] == "s3://assets/pricey.png"
        harvesters = categories[VehicleCategory.HARVESTERS.slug]
        assert (harvesters["count"], harvesters["image"]) == (1, None)

    def test_category_slug_is_usable_as_filter(self, client: TestClient, db):
        """
        A returned slug should work directly as the 'category' query param on GET /vehicles,
        filtering on the raw key it maps to.
        """
        category = next(iter(VehicleCategory))
        db.add(
            Vehicle(
                config_path="vehicles/a.xml",
                name="a",
                category=category.name,
                category_label=category.value,
            )
        )
        db.add(
            Vehicle(
                config_path="vehicles/b.xml",
                name="b",
                category="OTHERCATEGORY",
                category_label="Other Category",
            )
        )
        db.commit()

        categories = client.get(self.CATEGORIES_URL).json()
        assert {"slug": category.slug, "label": category.value} in [
            {"slug": c["slug"], "label": c["label"]} for c in categories
        ]

        filtered = client.get(self.VEHICLES_URL, params={"category": category.slug})
        assert filtered.status_code == status.HTTP_200_OK
        vehicles = filtered.json()["vehicles"]
        assert len(vehicles) == 1
        assert vehicles[0]["name"] == "a"
