"""
Module containing unit tests for the loadedFruitTypes.xml parser.
"""

from src.api.parsers.xml.crops.loaded_fruit_types_parser import LoadedFruitTypesXmlParser


class TestLoadedFruitTypesXmlParser:
    """
    Tests for parsing the fruit types the game loaded.
    """

    def test_returns_shown_fruit_types_upper_cased(self):
        xml = b"""<fruitTypes>
<map id="MapUS" title="Riverbend Springs"/>
<fruitType name="WHEAT" shownOnMap="true" xmlFilename="data/foliage/wheat/wheat.xml"/>
<fruitType name="onion" shownOnMap="true" xmlFilename="data/foliage/onion/onion.xml"/>
<fruitType name="MEADOW" shownOnMap="false" xmlFilename="data/foliage/meadow/meadowUS.xml"/>
<fruitType shownOnMap="true"/>
</fruitTypes>"""

        assert LoadedFruitTypesXmlParser().parse(xml) == {"WHEAT", "ONION"}
