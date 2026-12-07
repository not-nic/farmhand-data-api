"""
Module containing unit tests for the PrecisionFarming.xml nitrogen requirement parser.
"""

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
