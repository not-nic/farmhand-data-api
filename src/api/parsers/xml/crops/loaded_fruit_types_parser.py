"""
Parser for Farming Simulator loadedFruitTypes.xml, a runtime dump of every
fruit type loaded on a base map with all DLCs active.
"""

from src.api.parsers.xml.base_parser import BaseXmlParser


class LoadedFruitTypesXmlParser(BaseXmlParser[set[str]]):
    """
    Parses a loadedFruitTypes.xml file into the fruit types shown on the map.
    """

    def parse(self, content: bytes) -> set[str]:
        """
        :param content: Raw bytes of a loadedFruitTypes.xml file.
        :return: Upper-case fruit type names with shownOnMap="true".
        :raises ParseError: If the content is not valid XML.
        """
        root = self._load(content)
        return {
            name.upper()
            for fruit_type in root.findall("fruitType")
            if fruit_type.get("shownOnMap") == "true" and (name := fruit_type.get("name"))
        }
