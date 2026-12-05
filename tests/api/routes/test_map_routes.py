"""
Tests for the GET /maps route.
"""

from fastapi import status
from fastapi.testclient import TestClient

from src.api.constants import AssetType, FarmhandMapFilters, IngestionStatus
from src.api.core.config import settings
from src.api.core.db.models import Asset, Farmland, InfoLayer, Map, MapInformation, ModDescription


def _add_map(
    db,
    map_id: int,
    name: str,
    *,
    category: FarmhandMapFilters = FarmhandMapFilters.EUROPEAN_MAPS,
    author: str = "user",
    version: str = "1.0.0.0",
    release_date: str = "2025-04-30",
    ingestion_status: IngestionStatus = IngestionStatus.COMPLETE,
    tagline: str | None = None,
    width: int | None = None,
    height: int | None = None,
    icon_uri: str | None = None,
    overview_uri: str | None = None,
    farmlands: tuple[bool, ...] = (False,),
) -> Map:
    """
    Create a map and its related rows for the GET /maps tests.

    :param db: Database session fixture.
    :param map_id: The map's ModHub ID.
    :param name: The map's name.
    :param category: The map's category.
    :param author: The map's author.
    :param version: The map's version.
    :param release_date: The map's release date, stored as a raw string.
    :param ingestion_status: The map's ingestion status.
    :param tagline: (Optional) tagline, creates a ModDescription row.
    :param width: (Optional) map width, creates/updates a MapInformation row.
    :param height: (Optional) map height, creates/updates a MapInformation row.
    :param icon_uri: (Optional) S3 URI of the map's icon asset.
    :param overview_uri: (Optional) S3 URI of the map's overview asset.
    :param farmlands: A tuple of 'default' flags, one per farmland to create.
    :return: The created Map row.
    """
    map_row = Map(
        id=map_id,
        name=name,
        category=category.value,
        author=author,
        release_date=release_date,
        version=version,
        ingestion_status=ingestion_status,
    )
    db.add(map_row)
    db.flush()

    if tagline is not None:
        db.add(ModDescription(map_id=map_id, tagline=tagline))

    if width is not None or height is not None:
        db.add(MapInformation(map_id=map_id, width=width, height=height))

    if icon_uri is not None:
        db.add(
            Asset(map_id=map_id, asset_type=AssetType.ICON, filename="icon.dds", asset_uri=icon_uri)
        )

    if overview_uri is not None:
        db.add(
            Asset(
                map_id=map_id,
                asset_type=AssetType.OVERVIEW,
                filename="overview.dds",
                asset_uri=overview_uri,
            )
        )

    if farmlands:
        info_layer = InfoLayer(map_id=map_id, layer_key="farmlands")
        db.add(info_layer)
        db.flush()
        for number, default in enumerate(farmlands, start=1):
            db.add(
                Farmland(map_id=map_id, info_layer_id=info_layer.id, number=number, default=default)
            )

    db.commit()
    return map_row


class TestGetMapPreviews:
    """
    Tests for GET /maps.
    """

    MAPS_URL = f"{settings.API_V1_STR}/maps"

    def test_preview_shape(self, client: TestClient, db):
        """
        Previews contain only the lightweight preview fields.
        """
        _add_map(
            db,
            map_id=1,
            name="Custom Farms",
            category=FarmhandMapFilters.EUROPEAN_MAPS,
            author="user",
            version="1.0.0.0",
            release_date="2025-04-30",
            tagline="A lovely little farm.",
            width=2048,
            height=2048,
            icon_uri="s3://assets/1/icon.webp",
            overview_uri="s3://assets/1/overview.webp",
            farmlands=(True, False, False),
        )

        response = client.get(self.MAPS_URL)

        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["count"] == 1
        assert body["maps"] == [
            {
                "id": 1,
                "name": "Custom Farms",
                "category": "map_europe",
                "author": "user",
                "version": "1.0.0.0",
                "release_date": "2025-04-30",
                "tagline": "A lovely little farm.",
                "width": 2048,
                "height": 2048,
                "icon_uri": "s3://assets/1/icon.webp",
                "overview_uri": "s3://assets/1/overview.webp",
                "farmland_count": 3,
                "starting_farmland_count": 1,
            }
        ]

    def test_farmland_and_starting_farmland_counts(self, client: TestClient, db):
        """
        Previews count all farmlands and starting farmlands separately.
        """
        _add_map(db, map_id=1, name="No Starting", farmlands=(False, False))
        _add_map(db, map_id=2, name="Some Farmlands", farmlands=(True, True, False))

        previews = {m["id"]: m for m in client.get(self.MAPS_URL).json()["maps"]}

        assert (previews[1]["farmland_count"], previews[1]["starting_farmland_count"]) == (2, 0)
        assert (previews[2]["farmland_count"], previews[2]["starting_farmland_count"]) == (3, 2)

    def test_maps_without_farmlands_are_excluded(self, client: TestClient, db):
        """
        Maps without farmlands are excluded.
        """
        _add_map(db, map_id=1, name="Built", farmlands=(True,))
        _add_map(db, map_id=2, name="Not Built", farmlands=())

        body = client.get(self.MAPS_URL).json()

        assert [m["id"] for m in body["maps"]] == [1]

    def test_only_parsed_or_completed_maps_are_returned(self, client: TestClient, db):
        """
        Only PARSED and COMPLETE maps are returned.
        """
        _add_map(db, map_id=1, name="Finished", ingestion_status=IngestionStatus.COMPLETE)
        _add_map(db, map_id=7, name="Parsed", ingestion_status=IngestionStatus.PARSED)
        for pending_id, status_value in enumerate(
            (
                IngestionStatus.PENDING,
                IngestionStatus.DOWNLOADED,
                IngestionStatus.EXTRACTED,
                IngestionStatus.FAILED,
            ),
            start=2,
        ):
            _add_map(
                db,
                map_id=pending_id,
                name=f"Unfinished {pending_id}",
                ingestion_status=status_value,
            )

        body = client.get(self.MAPS_URL).json()

        assert body["count"] == 2
        assert {m["id"] for m in body["maps"]} == {1, 7}

    def test_category_filter(self, client: TestClient, db):
        """
        The category param filters previews by category.
        """
        _add_map(db, map_id=1, name="Euro Map", category=FarmhandMapFilters.EUROPEAN_MAPS)
        _add_map(db, map_id=2, name="US Map", category=FarmhandMapFilters.NORTH_AMERICAN_MAPS)

        response = client.get(self.MAPS_URL, params={"category": "map_europe"})

        assert response.status_code == status.HTTP_200_OK
        body = response.json()
        assert body["count"] == 1
        assert body["maps"][0]["name"] == "Euro Map"

    def test_category_filter_rejects_invalid_value(self, client: TestClient, db):
        """
        An invalid category returns 422.
        """
        response = client.get(self.MAPS_URL, params={"category": "not_a_real_category"})

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_asset_uris_present_and_absent(self, client: TestClient, db):
        """
        Asset URIs are set when the asset exists and None otherwise.
        """
        _add_map(
            db,
            map_id=1,
            name="With Assets",
            icon_uri="s3://assets/1/icon.webp",
            overview_uri="s3://assets/1/overview.webp",
        )
        _add_map(db, map_id=2, name="Without Assets")

        previews = {m["id"]: m for m in client.get(self.MAPS_URL).json()["maps"]}

        assert previews[1]["icon_uri"] == "s3://assets/1/icon.webp"
        assert previews[1]["overview_uri"] == "s3://assets/1/overview.webp"
        assert previews[2]["icon_uri"] is None
        assert previews[2]["overview_uri"] is None

    def test_results_are_ordered_by_name(self, client: TestClient, db):
        """
        Previews are ordered by name.
        """
        _add_map(db, map_id=3, name="Zulu Farms")
        _add_map(db, map_id=1, name="Alpha Farms")
        _add_map(db, map_id=2, name="Mike Farms")

        names = [m["name"] for m in client.get(self.MAPS_URL).json()["maps"]]

        assert names == ["Alpha Farms", "Mike Farms", "Zulu Farms"]

    def test_returns_empty_list_when_no_maps(self, client: TestClient, db):
        """
        No available maps returns an empty list.
        """
        response = client.get(self.MAPS_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {"maps": [], "count": 0}
