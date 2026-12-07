"""
Module containing unit tests for the maps_fillTypes.xml crop price parser.
"""

from src.api.parsers.xml.crops.fill_types_parser import FillTypesXmlParser


class TestFillTypesXmlParser:
    """
    Tests for parsing crop sale prices from maps_fillTypes.xml.
    """

    def test_prices_are_keyed_by_upper_case_name(self):
        xml = b"""<map><fillTypes>
<fillType name="BARLEY"><economy pricePerLiter="0.313"/></fillType>
<fillType name="MAIZE"><economy pricePerLiter="0.191"/></fillType>
</fillTypes></map>"""

        prices = FillTypesXmlParser().parse(xml)

        assert prices == {"BARLEY": 0.313, "MAIZE": 0.191}

    def test_fill_types_without_economy_are_skipped(self):
        xml = b"""<map><fillTypes>
<fillType name="AIR"/>
<fillType name="STRAW"><economy pricePerLiter="0.05"/></fillType>
</fillTypes></map>"""

        prices = FillTypesXmlParser().parse(xml)

        assert prices == {"STRAW": 0.05}
