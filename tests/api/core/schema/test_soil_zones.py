"""
Module containing unit tests for the soil zones response model.
"""

from src.api.core.schema.maps.farmlands import FarmlandResponse, SoilZones

POLYGON = [[0, 0], [4, 0], [4, 4], [0, 4]]


class TestSoilZones:
    """
    Tests for the stored and returned shape of a farmland's soil zones.
    """

    def test_dump_drops_soils_without_zones(self):
        """
        Test that unset soils are left out when zones are dumped.
        """
        assert SoilZones(loam=[POLYGON]).model_dump() == {"loam": [POLYGON]}

    def test_response_dump_drops_soils_without_zones(self):
        """
        Test that unset soils are left out when a farmland response is dumped.
        """
        response = FarmlandResponse(number=1, soil_zones={"silty_clay": [POLYGON]})

        assert response.model_dump()["soil_zones"] == {"silty_clay": [POLYGON]}

    def test_response_without_zones_is_none(self):
        """
        Test that soil zones are None when a farmland hasn't had them computed.
        """
        assert FarmlandResponse(number=1).soil_zones is None
