"""
Parser for Farming Simulator maps_fruitTypes.xml, a map's default fruit type list.
"""

from src.api.parsers.xml.base_parser import BaseXmlParser


class FruitTypesXmlParser(BaseXmlParser[list[str]]):
    """
    Parses a maps_fruitTypes.xml file into its listed foliage filenames.
    """

    def parse(self, content: bytes) -> list[str]:
        """
        :param content: Raw bytes of a maps_fruitTypes.xml file.
        :return: Each <fruitType filename="..."/> value, as written (e.g. "$data/foliage/wheat/wheat.xml").
        """
        root = self._load(content)
        return [
            filename
            for fruit_type in root.findall("fruitTypes/fruitType")
            if (filename := fruit_type.get("filename"))
        ]
