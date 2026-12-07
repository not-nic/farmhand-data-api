"""
Module containing unit tests for the crop foliageType XML parser.
"""

import pytest

from src.api.parsers.xml.crops.foliage_parser import FoliageXmlParser
from tests.crop_xml import foliage_xml


class TestFoliageXmlParser:
    """
    Tests for parsing a crop's foliageType XML into a FoliageCropModel.
    """

    def test_handles_a_utf8_bom(self):
        """
        The real game files ship with a UTF-8 BOM; the parser should handle it transparently.
        """
        crop = FoliageXmlParser().parse(b"\xef\xbb\xbf" + foliage_xml("barley"))

        assert crop is not None
        assert crop.fruit_type == "BARLEY"

    def test_lawn_with_shown_on_map_false_is_none(self):
        assert FoliageXmlParser().parse(foliage_xml("lawn", shown_on_map=False)) is None

    def test_deco_without_fruit_type_is_none(self):
        xml = b'<foliageType><foliageLayer><foliageState name="default"/></foliageLayer></foliageType>'

        assert FoliageXmlParser().parse(xml) is None

    def test_yield_seed_and_flags_from_fruit_type(self):
        crop = FoliageXmlParser().parse(
            foliage_xml(
                "barley",
                harvest_liters=2.5,
                seed_liters=0.03,
                needs_rolling=True,
                root_crop=True,
            )
        )

        assert crop.fruit_type == "BARLEY"
        assert crop.name == "barley"
        assert crop.yield_liters_per_sqm == pytest.approx(2.5)
        assert crop.seed_liters_per_sqm == pytest.approx(0.03)
        assert crop.needs_rolling is True
        assert crop.root_crop is True

    def test_color_conversion_from_linear_rgb(self):
        crop = FoliageXmlParser().parse(foliage_xml("grape", color="0.1046 0.1022 0.2664 1"))

        assert crop.color == "#5b5a8d"

    def test_planted_in_lists_planting_allowed_periods_in_order(self):
        xml = foliage_xml(
            periods=(
                '<period name="EARLY_AUTUMN" plantingAllowed="true"/>'
                '<period name="MID_AUTUMN" plantingAllowed="true"/>'
            )
        )

        crop = FoliageXmlParser().parse(xml)

        assert crop.planted_in == ["September", "October"]
        assert crop.harvested_in == []

    def test_harvest_ready_state_is_reached_the_period_after_planting(self):
        """
        Maize-style: a single update into a state flagged isHarvestReady becomes
        ready the month after the period whose update produced it.
        """
        xml = foliage_xml(
            states=(
                '<foliageState name="invisible"/>'
                '<foliageState name="harvestReady3" isHarvestReady="true"/>'
                '<foliageState name="dead" isWithered="true"/>'
            ),
            periods=(
                '<period name="EARLY_SPRING" plantingAllowed="true">'
                '<update startState="invisible" endState="harvestReady3"/></period>'
                '<period name="MID_SPRING">'
                '<update startState="harvestReady3" endState="dead"/></period>'
            ),
        )

        crop = FoliageXmlParser().parse(xml)

        assert crop.planted_in == ["March"]
        assert crop.harvested_in == ["April"]

    def test_is_preparable_state_counts_as_harvest_ready(self):
        """
        Potato-style: a state flagged isPreparable counts as harvest-ready too.
        """
        xml = foliage_xml(
            states=(
                '<foliageState name="invisible"/>'
                '<foliageState name="ready" isPreparable="true"/>'
                '<foliageState name="dead" isWithered="true"/>'
            ),
            periods=(
                '<period name="EARLY_SPRING" plantingAllowed="true">'
                '<update startState="invisible" endState="ready"/></period>'
                '<period name="MID_SPRING">'
                '<update startState="ready" endState="dead"/></period>'
            ),
        )

        crop = FoliageXmlParser().parse(xml)

        assert crop.harvested_in == ["April"]

    def test_harvest_order_follows_step_not_calendar_offset(self):
        """
        Canola-style: two plantings reach harvest-ready at different step counts.
        The result reached in fewer steps sorts first, even if its calendar
        month falls after the other result's.
        """
        xml = foliage_xml(
            states=(
                '<foliageState name="invisible"/><foliageState name="mid"/>'
                '<foliageState name="ready" isHarvestReady="true"/>'
                '<foliageState name="dead" isWithered="true"/>'
            ),
            periods=(
                '<period name="EARLY_SPRING" plantingAllowed="true">'
                '<update startState="invisible" endState="mid"/></period>'
                '<period name="MID_SPRING">'
                '<update startState="mid" endState="ready"/></period>'
                '<period name="LATE_SPRING" plantingAllowed="true">'
                '<update startState="invisible" endState="ready"/>'
                '<update startState="ready" endState="dead"/></period>'
                '<period name="EARLY_SUMMER">'
                '<update startState="ready" endState="dead"/></period>'
            ),
        )

        crop = FoliageXmlParser().parse(xml)

        assert crop.planted_in == ["March", "May"]
        assert crop.harvested_in == ["June", "May"]

    def test_crop_that_never_reaches_a_harvest_state_has_no_harvest(self):
        """
        A crop whose only growth update leads straight to a withered state (e.g. frost
        kills it before it matures) should report no harvest at all.
        """
        xml = foliage_xml(
            states=(
                '<foliageState name="invisible"/><foliageState name="dead" isWithered="true"/>'
            ),
            periods=(
                '<period name="EARLY_SPRING" plantingAllowed="true">'
                '<update startState="invisible" endState="dead"/></period>'
            ),
        )

        crop = FoliageXmlParser().parse(xml)

        assert crop.planted_in == ["March"]
        assert crop.harvested_in == []

    def test_sown_state_falls_back_to_seasonal_initial_state(self):
        """
        Crops with no "invisible" growth state (e.g. rice, grape) start from
        <seasonal initialState>, not "invisible" (which would never transition).
        """
        xml = b"""<foliageType>
<fruitType name="test" shownOnMap="true">
    <harvest litersPerSqm="1.0"/>
    <seeding litersPerSqm="0.01" isAvailable="true"/>
</fruitType>
<foliageLayer>
    <foliageState name="growing"/>
    <foliageState name="ready" isHarvestReady="true"/>
    <foliageState name="dead" isWithered="true"/>
</foliageLayer>
<growth><seasonal initialState="growing">
    <period name="EARLY_SPRING" plantingAllowed="true">
        <update startState="growing" endState="ready"/>
    </period>
    <period name="MID_SPRING">
        <update startState="ready" endState="dead"/>
    </period>
</seasonal></growth>
</foliageType>"""

        crop = FoliageXmlParser().parse(xml)

        assert crop.harvested_in == ["April"]

    def test_raw_name_keeps_its_original_casing(self):
        """
        FoliageCropModel.name keeps the fruitType name as written (e.g. "winterWheat"),
        unlike fruit_type which is upper-cased for the catalogue key.
        """
        crop = FoliageXmlParser().parse(foliage_xml("winterWheat"))

        assert crop.fruit_type == "WINTERWHEAT"
        assert crop.name == "winterWheat"
