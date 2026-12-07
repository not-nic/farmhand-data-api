"""
Parser for Farming Simulator maps_fillTypes.xml, read for crop sale prices.
"""

from src.api.parsers.xml.base_parser import BaseXmlParser


class FillTypesXmlParser(BaseXmlParser[dict[str, float]]):
    """
    Parses a maps_fillTypes.xml file into fill type prices, keyed by upper-case name.
    """

    def parse(self, content: bytes) -> dict[str, float]:
        """
        :param content: Raw bytes of a maps_fillTypes.xml file.
        :return: Price per litre by upper-case fill type name, only those with an <economy>.
        :raises ParseError: If the content is not valid XML.
        """
        root = self._load(content)
        prices: dict[str, float] = {}
        for fill_type in root.findall("fillTypes/fillType"):
            name = fill_type.get("name")
            economy = fill_type.find("economy")
            price = self._to_float(economy.get("pricePerLiter")) if economy is not None else None
            if not name or price is None:
                continue
            prices[name.upper()] = price
        return prices
