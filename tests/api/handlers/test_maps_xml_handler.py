"""
Module containing unit tests for parsing a map's maps.xml.
"""

from src.api.parsers.xml.maps_xml_parser import MapsXmlParser
from tests.utils import load_test_resource


class TestMapsXmlSoilMap:
    """
    Tests for reading the soil map from a maps.xml.
    """

    def test_parses_soil_map_path(self):
        parsed = MapsXmlParser().parse(load_test_resource("maps.xml").encode())

        assert parsed.soil_map_path == "maps/data/infoLayer_soilMap.grle"
