"""
Module containing unit tests for the soil map builder's soil zones.
"""

import numpy as np
import pytest

from src.api.builder.soil_map_builder import SoilMapBuilder
from src.api.core.db.models import Map, MapInformation

MAP_ID = 1
LOAMY_SAND = 0
LOAM = 2


def square(size: int, value: int = 1) -> np.ndarray:
    """
    Build a square block of one farmland number.

    :param size: (int) side length in pixels
    :param value: (int) farmland number
    :return: (np.ndarray) the filled block
    """
    return np.full((size, size), value, dtype=np.uint8)


class TestSoilMapBuilderZones:
    """
    Tests for tracing the polygons each soil type covers within a farmland.
    """

    @pytest.fixture
    def builder(self, db) -> SoilMapBuilder:
        return SoilMapBuilder(db)

    @pytest.fixture
    def two_soil_field(self, builder, mocker) -> np.ndarray:
        """
        A 20x20 field in a 30x30 layer, loamy sand on its left half and loam on its right.
        """
        farmlands = np.zeros((30, 30), dtype=np.uint8)
        farmlands[5:25, 5:25] = 1
        soil = np.zeros((30, 30), dtype=np.uint8)
        soil[:, 15:] = LOAM
        mocker.patch.object(builder, "_load_layer_pixels", return_value=farmlands)
        return soil

    def zones(self, builder, soil, width=30) -> dict | None:
        aligned = builder._align_soil_map(MAP_ID, soil)
        map_obj = Map(id=MAP_ID, information=MapInformation(map_id=MAP_ID, width=width))
        return builder._compute_zones(aligned, {1}, map_obj)

    def test_zones_traced_for_each_soil_in_a_two_soil_field(self, builder, two_soil_field):
        """
        Test that each soil in a field gets its own polygon when the field has two soils.
        """
        zones = self.zones(builder, two_soil_field)

        assert set(zones[1]) == {"loamy_sand", "loam"}

    def test_zone_polygon_matches_its_soil_area(self, builder, two_soil_field):
        """
        Test that a zone's polygon spans the soil's pixels when the field is traced.
        """
        xs = [x for x, _ in self.zones(builder, two_soil_field)[1]["loam"][0]]

        assert (min(xs), max(xs)) == (15, 24)

    def test_specks_are_dropped(self, builder, mocker):
        """
        Test that a patch below the minimum area is dropped when a soil only has a speck.
        """
        farmlands = np.zeros((30, 30), dtype=np.uint8)
        farmlands[5:25, 5:25] = 1
        soil = np.zeros((30, 30), dtype=np.uint8)
        soil[10:12, 10:12] = LOAM
        mocker.patch.object(builder, "_load_layer_pixels", return_value=farmlands)

        assert "loam" not in self.zones(builder, soil)[1]

    def test_multiple_patches_are_kept(self, builder, mocker):
        """
        Test that every patch of a soil is returned when a soil has several in one field.
        """
        farmlands = np.zeros((30, 30), dtype=np.uint8)
        farmlands[5:25, 5:25] = 1
        soil = np.zeros((30, 30), dtype=np.uint8)
        soil[6:14, 6:14] = LOAM
        soil[17:24, 17:24] = LOAM
        mocker.patch.object(builder, "_load_layer_pixels", return_value=farmlands)

        assert len(self.zones(builder, soil)[1]["loam"]) == 2

    @pytest.mark.parametrize(("width", "scale"), [(30, 1), (60, 2)])
    def test_zones_are_scaled_like_farmland_coordinates(
        self, builder, two_soil_field, width, scale
    ):
        """
        Test that vertices scale by meters per pixel when the map is wider than the layer.
        """
        xs = [x for x, _ in self.zones(builder, two_soil_field, width)[1]["loam"][0]]

        assert min(xs) == 15 * scale

    def test_zones_follow_the_resolution_of_the_farmlands_layer(self, builder, mocker):
        """
        Test that a half resolution soil map lines up when it is resized to the farmlands layer.
        """
        mocker.patch.object(builder, "_load_layer_pixels", return_value=np.pad(square(20), 5))
        soil = np.zeros((15, 15), dtype=np.uint8)
        soil[:, 8:] = LOAM

        xs = [x for x, _ in self.zones(builder, soil)[1]["loam"][0]]

        assert min(xs) == 16

    def test_zones_skipped_without_map_width(self, builder, two_soil_field):
        """
        Test that no zones are returned when the map has no width to place them with.
        """
        assert self.zones(builder, two_soil_field, width=None) is None

    def test_window_covers_only_the_farmland_when_padded(self, builder):
        """
        Test that a farmland's window is its bounding box plus a margin when it is cropped.
        """
        farmlands = np.zeros((30, 30), dtype=np.uint8)
        farmlands[10:20, 12:22] = 3

        window = builder._farmland_windows(farmlands, {3})[3]

        assert (window[0].start, window[0].stop, window[1].start, window[1].stop) == (8, 22, 10, 24)
