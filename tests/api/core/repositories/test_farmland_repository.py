"""
Module containing unit tests for the farmland repository.
"""

import pytest

from src.api.core.db.models import Farmland, InfoLayer, Map
from src.api.core.repositories.farmland_repository import FarmlandRepository


class TestFarmlandRepository:
    """
    Tests for finding farmlands awaiting soil work.
    """

    @pytest.fixture
    def repository(self, db) -> FarmlandRepository:
        game_map = Map(name="map", category="map", author="a", version="1")
        db.add(game_map)
        db.flush()
        layer = InfoLayer(map_id=game_map.id, layer_key="farmlands")
        db.add(layer)
        db.flush()
        for number, (soil_types, soil_zones) in enumerate(
            [(None, None), ({"loam": 100.0}, None), ({"loam": 100.0}, {"loam": []})], start=1
        ):
            db.add(
                Farmland(
                    map_id=game_map.id,
                    info_layer_id=layer.id,
                    number=number,
                    soil_types=soil_types,
                    soil_zones=soil_zones,
                )
            )
        db.commit()
        return FarmlandRepository(db)

    def test_pending_soil_types_include_farmlands_missing_zones(self, repository):
        """
        Test that farmlands with soil types but no zones are pending when backfilling.
        """
        assert {f.number for f in repository.get_pending_soil_types()} == {1, 2}
