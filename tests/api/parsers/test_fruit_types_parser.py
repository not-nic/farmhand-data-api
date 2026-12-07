"""
Module containing unit tests for the maps_fruitTypes.xml parser.
"""

from src.api.parsers.xml.crops.fruit_types_parser import FruitTypesXmlParser


class TestFruitTypesXmlParser:
    """
    Tests for parsing a map's default fruit type list.
    """

    def test_returns_filenames_as_written(self):
        xml = b"""<map><fruitTypes>
<fruitType filename="$data/foliage/barley/barley.xml"/>
<fruitType filename="$data/foliage/maize/maize.xml"/>
</fruitTypes></map>"""

        filenames = FruitTypesXmlParser().parse(xml)

        assert filenames == [
            "$data/foliage/barley/barley.xml",
            "$data/foliage/maize/maize.xml",
        ]

    def test_entries_without_a_filename_are_skipped(self):
        xml = b"<map><fruitTypes><fruitType/></fruitTypes></map>"

        assert FruitTypesXmlParser().parse(xml) == []
