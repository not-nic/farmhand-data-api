"""
Parser for Farming Simulator storeItems XML files (e.g. storeItems_en.xml).
"""

from src.api.constants import ExcludedVehicleFolder, ExcludedVehicleType
from src.api.core.schema.vehicles.store_items import StoreItemModel
from src.api.parsers.xml.base_parser import BaseXmlParser
from src.api.utils import normalise_config_path, official_dlc_mod_path, strip_dlc_prefix


class StoreItemsXmlParser(BaseXmlParser[list[StoreItemModel]]):
    """
    Parses a storeItems XML file into a list of StoreItemModel, keeping only
    vehicles that are part of the base game or a DLC.
    """

    def parse(self, content: bytes) -> list[StoreItemModel]:
        """
        Parse storeItems XML bytes and return the in-scope vehicle items.

        Items flagged as mods (except official DLCs distributed as mods, e.g. Precision
        Farming), items that are not vehicles (placeables, animals, etc.), and trains,
        wagons and boats (see is_excluded) are dropped.

        :param content: Raw bytes of the storeItems XML file.
        :return: List of parsed StoreItemModel.
        :raises ParseError: If the content is not valid XML.
        """
        root = self._load(content)
        items: list[StoreItemModel] = []

        for item in root.findall("item"):
            xml_filename = item.get("xmlFilename", "")
            is_mod = item.get("isMod", "false").lower() == "true"
            if is_mod and official_dlc_mod_path(xml_filename) is None:
                continue

            config_path = normalise_config_path(xml_filename)
            if config_path is None:
                continue

            functions = [
                f.text.strip() for f in item.findall("function") if f.text and f.text.strip()
            ]
            if self.is_excluded(config_path, functions):
                continue

            items.append(
                StoreItemModel(
                    config_path=config_path,
                    name=item.get("name", ""),
                    brand=item.get("brand") or None,
                    category=item.get("category") or None,
                    price=int(float(item.get("price") or 0)),
                    dlc=item.get("dlcTitle") or None,
                    functions=functions,
                )
            )

        return items

    @staticmethod
    def is_excluded(config_path: str, functions: list[str]) -> bool:
        """
        :param config_path: A canonical config path, e.g. "pdlc/pack/vehicles/train/wagon/wagon.xml".
        :param functions: The item's raw function keys, e.g. ["$l10n_function_sportBoat"].
        :return: True for trains, wagons and boats.
        """
        parts = strip_dlc_prefix(config_path).lower().split("/")
        if len(parts) > 1 and parts[1] in ExcludedVehicleFolder:
            return True
        return any(name in f.lower() for f in functions for name in ExcludedVehicleType)
