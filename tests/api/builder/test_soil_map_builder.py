"""
Module containing unit tests for the soil map builder.
"""

import numpy as np
import pytest

from src.api.builder.base_layer_builder import FARMLANDS_LAYER_KEY, SOIL_MAP_LAYER_KEY
from src.api.builder.soil_map_builder import SoilMapBuilder
from src.api.core.db.models import Farmland, InfoLayer, Map
from src.api.core.exceptions import LayerNotReadyError

MAP_ID = 1

# 4x4 farmlands layer: farmland 1 on the left half, farmland 2 on the right.
FARMLANDS_PIXELS = np.array(
    [
        [1, 1, 2, 2],
        [1, 1, 2, 2],
        [1, 1, 2, 2],
        [1, 1, 2, 2],
    ],
    dtype=np.uint8,
)

# 2x2 soil map at half resolution: loamy sand / loam on the left, silty clay on the right.
SOIL_PIXELS = np.array(
    [
        [0, 3],
        [2, 3],
    ],
    dtype=np.uint8,
)


class TestSoilMapBuilder:
    """
    Tests for computing farmland soil type composition.
    """

    @pytest.fixture
    def builder(self, db) -> SoilMapBuilder:
        return SoilMapBuilder(db)

    @pytest.fixture
    def farmlands(self, builder, mocker) -> list[Farmland]:
        farmlands = [Farmland(map_id=MAP_ID, number=1), Farmland(map_id=MAP_ID, number=2)]
        mocker.patch.object(
            builder.farmland_repository, "get_pending_soil_types", return_value=farmlands
        )
        return farmlands

    def test_process_map_stores_soil_percentages(self, builder, farmlands, mocker):
        soil_layer = InfoLayer(map_id=MAP_ID, layer_key=SOIL_MAP_LAYER_KEY, is_ingested=True)
        mocker.patch.object(
            builder.info_layer_repository, "get_by_map_and_key", return_value=soil_layer
        )
        pixels = {FARMLANDS_LAYER_KEY: FARMLANDS_PIXELS, SOIL_MAP_LAYER_KEY: SOIL_PIXELS}
        mocker.patch.object(
            builder, "_load_layer_pixels", side_effect=lambda map_id, key: pixels[key]
        )
        update = mocker.patch.object(builder.farmland_repository, "update")

        builder.process_map(Map(id=MAP_ID), None)

        update.assert_any_call(farmlands[0], soil_types={"loamy_sand": 50.0, "loam": 50.0})
        update.assert_any_call(farmlands[1], soil_types={"silty_clay": 100.0})

    def test_process_map_without_soil_map_stores_empty(self, builder, farmlands, mocker):
        mocker.patch.object(
            builder.info_layer_repository, "get_by_map_and_key", return_value=None
        )
        update = mocker.patch.object(builder.farmland_repository, "update")

        builder.process_map(Map(id=MAP_ID), None)

        update.assert_any_call(farmlands[0], soil_types={})
        update.assert_any_call(farmlands[1], soil_types={})

    def test_process_map_skips_layer_not_ready(self, builder, farmlands, mocker):
        soil_layer = InfoLayer(map_id=MAP_ID, layer_key=SOIL_MAP_LAYER_KEY, is_ingested=False)
        mocker.patch.object(
            builder.info_layer_repository, "get_by_map_and_key", return_value=soil_layer
        )
        mocker.patch.object(builder, "_load_layer_pixels", side_effect=LayerNotReadyError("not ready"))
        update = mocker.patch.object(builder.farmland_repository, "update")

        builder.process_map(Map(id=MAP_ID), None)

        update.assert_not_called()

    def test_composition_ignores_unknown_values(self):
        farmlands = np.array([[1, 1, 1, 1]], dtype=np.uint8)
        soil = np.array([[0, 1, 1, 7]], dtype=np.uint8)

        result = SoilMapBuilder._composition(farmlands, soil, SoilMapBuilder.SOIL_TYPE_KEYS)

        assert result == {1: {"loamy_sand": 25.0, "sandy_loam": 50.0}}
