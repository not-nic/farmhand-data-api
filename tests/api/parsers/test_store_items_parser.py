"""
Module containing unit tests for the storeItems XML parser.
"""

import pytest

from src.api.parsers.xml.vehicles.store_items_parser import StoreItemsXmlParser


class TestStoreItemsXmlParser:
    """
    Tests for parsing storeItems XML. Trains, their wagons and boats aren't shop
    vehicles, so they're never ingested.
    """

    STORE_ITEMS = """<storeItems>
<item name="728 Vario" brand="Fendt" category="TRACTORSL" price="250000"
      xmlFilename="data/vehicles/fendt/vario700/vario700.xml"/>
<item name="Grain Wagon" brand="None" category="MISC" price="1"
      xmlFilename="data/vehicles/train/wagonGrainEU/wagonGrainEU.xml"/>
<item name="Sport Boat" brand="Lizard" category="CARS" price="50000" dlcTitle="Highlands Fishing"
      xmlFilename="C:/Steam/Farming Simulator 25/pdlc/fishPack/vehicles/lizard/boatFishing/boatFishing.xml">
  <function>$l10n_function_sportBoat</function>
</item>
<item name="Auger Wagon" brand="Kinze" category="AUGERWAGONS" price="40000"
      xmlFilename="data/vehicles/kinze/augerWagon/augerWagon.xml">
  <function>$l10n_function_augerWagon</function>
</item>
</storeItems>"""

    def test_parser_keeps_precision_farming_but_no_other_mods(self):
        mods = "C:/Users/x/Documents/My Games/FarmingSimulator2025/mods"
        store_items = f"""<storeItems>
<item name="WPS 24 TT" brand="Hawe" isMod="true" dlcTitle="Precision Farming"
      xmlFilename="{mods}/FS25_precisionFarming/vehicles/hawe/wps24TT/wps24TT.xml"/>
<item name="Custom Tractor" brand="Modder" isMod="true"
      xmlFilename="{mods}/FS25_customTractor/vehicles/custom/custom.xml"/>
</storeItems>"""

        [item] = StoreItemsXmlParser().parse(store_items.encode())

        assert item.config_path == "pdlc/precisionFarming/vehicles/hawe/wps24TT/wps24TT.xml"
        assert item.dlc == "Precision Farming"

    def test_parser_drops_trains_wagons_and_boats(self):
        items = StoreItemsXmlParser().parse(self.STORE_ITEMS.encode())

        assert [item.config_path for item in items] == [
            "vehicles/fendt/vario700/vario700.xml",
            "vehicles/kinze/augerWagon/augerWagon.xml",
        ]

    @pytest.mark.parametrize(
        ("config_path", "functions", "expected"),
        [
            ("vehicles/train/locomotiveUS/locomotiveUS.xml", [], True),
            ("pdlc/fishPack/vehicles/train/wagonGrain/wagonGrain.xml", [], True),
            (
                "pdlc/fishPack/vehicles/lizard/aquacultureVessel/a.xml",
                ["$l10n_function_aquacultureVessel"],
                True,
            ),
            ("vehicles/kinze/augerWagon/augerWagon.xml", ["$l10n_function_augerWagon"], False),
            ("vehicles/trainer/x/x.xml", [], False),
        ],
    )
    def test_is_excluded(self, config_path, functions, expected):
        assert StoreItemsXmlParser.is_excluded(config_path, functions) is expected
