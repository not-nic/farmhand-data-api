"""
Module containing unit tests for the PrecisionFarming.xml nitrogen requirement
and seed rate parser.
"""

import logging

from src.api.parsers.xml.crops.precision_farming_parser import PrecisionFarmingXmlParser

_PRECISION_FARMING = b"""<precisionFarming><nitrogenMap><fruitRequirements>
<fruitRequirement fruitTypeName="BARLEY">
    <soil soilTypeIndex="1" targetLevel="120" reduction="100" yieldPotential="0.8"/>
    <soil soilTypeIndex="2" targetLevel="160" reduction="140" yieldPotential="1.0"/>
    <soil soilTypeIndex="3" targetLevel="180" reduction="160" yieldPotential="1.25"/>
    <soil soilTypeIndex="4" targetLevel="140" reduction="120" yieldPotential="0.9"/>
</fruitRequirement>
<fruitRequirement fruitTypeName="MAIZE">
    <soil soilTypeIndex="1" targetLevel="160" reduction="120" reductionForage="100" yieldPotential="0.8"/>
</fruitRequirement>
</fruitRequirements></nitrogenMap></precisionFarming>"""


class TestPrecisionFarmingXmlParser:
    """
    Tests for parsing crop nitrogen requirements from PrecisionFarming.xml.
    """

    def test_parses_requirements_keyed_by_upper_case_fruit_type(self):
        requirements = PrecisionFarmingXmlParser().parse(_PRECISION_FARMING)

        assert set(requirements) == {"BARLEY", "MAIZE"}
        barley = requirements["BARLEY"]
        assert barley.nitrogen_targets == {
            "loamy_sand": 120.0,
            "sandy_loam": 160.0,
            "loam": 180.0,
            "silty_clay": 140.0,
        }
        assert barley.yield_potential["loam"] == 1.25
        assert barley.nitrogen_per_kg_ha == 180.0

    def test_requirement_without_soils_is_omitted(self):
        xml = b"""<precisionFarming><nitrogenMap><fruitRequirements>
<fruitRequirement fruitTypeName="EMPTY"/>
</fruitRequirements></nitrogenMap></precisionFarming>"""

        assert PrecisionFarmingXmlParser().parse(xml) == {}

    def test_finds_fruit_requirements_without_a_nitrogen_map_wrapper(self):
        """
        A map's own map.xml nests <fruitRequirements> directly under
        <precisionFarming>, with no <nitrogenMap> wrapper.
        """
        xml = b"""<map><precisionFarming><fruitRequirements>
<fruitRequirement fruitTypeName="RYE">
    <soil soilTypeIndex="1" targetLevel="140" reduction="140" yieldPotential="0.8"/>
    <soil soilTypeIndex="2" targetLevel="180" reduction="160" yieldPotential="1.0"/>
</fruitRequirement>
</fruitRequirements></precisionFarming></map>"""

        requirements = PrecisionFarmingXmlParser().parse(xml)

        assert "RYE" in requirements
        assert requirements["RYE"].nitrogen_targets["sandy_loam"] == 180.0

    def test_parses_seed_rates_from_base_layout(self):
        xml = b"""<precisionFarming><seedRateMap><fruitTypes>
<fruitType name="WHEAT">
    <seedRates rates="180 300 420" usages="0.01848 0.0308 0.04312"/>
    <soilTypes>
        <soilType index="1" yields="0.875 1.000 1.125"/>
        <soilType index="2" yields="0.950 1.000 1.000"/>
        <soilType index="3" yields="1.000 1.000 1.000"/>
        <soilType index="4" yields="0.777 1.000 1.111"/>
    </soilTypes>
</fruitType>
</fruitTypes></seedRateMap></precisionFarming>"""

        requirements = PrecisionFarmingXmlParser().parse(xml)

        assert set(requirements) == {"WHEAT"}
        seed_rates = requirements["WHEAT"].seed_rates
        assert seed_rates["low"].model_dump(mode="json") == {
            "seeds_per_sqm": 180.0,
            "liters_per_sqm": 0.01848,
            "yield_potential": {
                "loamy_sand": 0.875,
                "sandy_loam": 0.950,
                "loam": 1.000,
                "silty_clay": 0.777,
            },
        }
        assert seed_rates["medium"].seeds_per_sqm == 300.0
        assert seed_rates["high"].liters_per_sqm == 0.04312
        assert seed_rates["high"].yield_potential["loamy_sand"] == 1.125

    def test_parses_seed_rates_from_map_layout(self):
        """
        A map's own map.xml nests <seedRateMap> under <precisionFarming>, same as
        the base layout (unlike <nitrogenMap>, it keeps its wrapper there too).
        """
        xml = b"""<map><precisionFarming><seedRateMap><fruitTypes>
<fruitType name="RYE">
    <seedRates rates="301 331 361" usages="0.000809 0.000847 0.000924"/>
    <soilTypes>
        <soilType index="1" yields="0.800 1.000 1.250"/>
        <soilType index="2" yields="1.000 1.250 1.250"/>
        <soilType index="3" yields="1.250 1.000 0.800"/>
        <soilType index="4" yields="1.250 1.000 0.800"/>
    </soilTypes>
</fruitType>
</fruitTypes></seedRateMap></precisionFarming></map>"""

        requirements = PrecisionFarmingXmlParser().parse(xml)

        assert "RYE" in requirements
        assert requirements["RYE"].seed_rates["medium"].seeds_per_sqm == 331.0
        assert requirements["RYE"].nitrogen_targets is None

    def test_crop_only_in_seed_rate_map_has_no_nitrogen_fields(self):
        xml = b"""<precisionFarming><nitrogenMap><fruitRequirements>
<fruitRequirement fruitTypeName="BARLEY">
    <soil soilTypeIndex="1" targetLevel="120" reduction="100" yieldPotential="0.8"/>
</fruitRequirement>
</fruitRequirements></nitrogenMap>
<seedRateMap><fruitTypes>
<fruitType name="WHEAT">
    <seedRates rates="180 300 420" usages="0.01848 0.0308 0.04312"/>
</fruitType>
</fruitTypes></seedRateMap></precisionFarming>"""

        requirements = PrecisionFarmingXmlParser().parse(xml)

        assert set(requirements) == {"BARLEY", "WHEAT"}
        assert requirements["WHEAT"].seed_rates is not None
        assert requirements["WHEAT"].nitrogen_targets is None
        assert requirements["BARLEY"].seed_rates is None

    def test_crop_in_both_maps_merges_nitrogen_and_seed_rates(self):
        xml = b"""<precisionFarming><nitrogenMap><fruitRequirements>
<fruitRequirement fruitTypeName="WHEAT">
    <soil soilTypeIndex="1" targetLevel="120" reduction="100" yieldPotential="0.8"/>
</fruitRequirement>
</fruitRequirements></nitrogenMap>
<seedRateMap><fruitTypes>
<fruitType name="WHEAT">
    <seedRates rates="180 300 420" usages="0.01848 0.0308 0.04312"/>
</fruitType>
</fruitTypes></seedRateMap></precisionFarming>"""

        requirements = PrecisionFarmingXmlParser().parse(xml)

        wheat = requirements["WHEAT"]
        assert wheat.nitrogen_targets == {"loamy_sand": 120.0}
        assert wheat.seed_rates["low"].seeds_per_sqm == 180.0

    def test_seed_rates_missing_seed_rates_element_is_skipped(self):
        xml = b"""<precisionFarming><seedRateMap><fruitTypes>
<fruitType name="OILSEEDRADISH" bonusPerHa="200 150 100"/>
</fruitTypes></seedRateMap></precisionFarming>"""

        assert PrecisionFarmingXmlParser().parse(xml) == {}

    def test_malformed_seed_rates_values_are_ignored(self, caplog):
        xml = b"""<precisionFarming><seedRateMap><fruitTypes>
<fruitType name="WHEAT">
    <seedRates rates="180 300" usages="0.01848 0.0308 0.04312"/>
</fruitType>
</fruitTypes></seedRateMap></precisionFarming>"""

        with caplog.at_level(logging.WARNING):
            requirements = PrecisionFarmingXmlParser().parse(xml)

        assert requirements == {}
        assert "WHEAT" in caplog.text

    def test_malformed_soil_yields_are_ignored_but_other_soils_kept(self, caplog):
        xml = b"""<precisionFarming><seedRateMap><fruitTypes>
<fruitType name="WHEAT">
    <seedRates rates="180 300 420" usages="0.01848 0.0308 0.04312"/>
    <soilTypes>
        <soilType index="1" yields="0.875 1.000"/>
        <soilType index="2" yields="0.950 1.000 1.000"/>
    </soilTypes>
</fruitType>
</fruitTypes></seedRateMap></precisionFarming>"""

        with caplog.at_level(logging.WARNING):
            requirements = PrecisionFarmingXmlParser().parse(xml)

        seed_rates = requirements["WHEAT"].seed_rates
        assert "loamy_sand" not in seed_rates["low"].yield_potential
        assert seed_rates["low"].yield_potential["sandy_loam"] == 0.950
        assert "WHEAT" in caplog.text
