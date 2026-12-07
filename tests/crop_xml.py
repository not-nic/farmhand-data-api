"""
Shared inline XML snippets for crop parser, service and handler tests.
"""


def foliage_xml(
    name: str = "test",
    *,
    shown_on_map: bool = True,
    harvest_liters: float = 1.0,
    seed_liters: float = 0.01,
    needs_rolling: bool = False,
    root_crop: bool = False,
    color: str | None = None,
    states: str = "",
    periods: str = "",
) -> bytes:
    """
    Build a minimal foliageType XML snippet.

    :param states: Raw <foliageState> elements, e.g. '<foliageState name="ready" isHarvestReady="true"/>'.
    :param periods: Raw <period> elements under <growth><seasonal>.
    """
    map_colors = f'<mapColors default="{color}"/>' if color else ""
    return f"""<foliageType>
<fruitType name="{name}" shownOnMap="{str(shown_on_map).lower()}">
    {map_colors}
    <harvest litersPerSqm="{harvest_liters}"/>
    <soil increasesDensity="{str(root_crop).lower()}"/>
    <seeding needsRolling="{str(needs_rolling).lower()}" litersPerSqm="{seed_liters}" isAvailable="true"/>
</fruitType>
<foliageLayer>{states}</foliageLayer>
<growth><seasonal>{periods}</seasonal></growth>
</foliageType>""".encode()


BARLEY = foliage_xml("barley")
MAIZE = foliage_xml("maize")
POTATO = foliage_xml("potato")
GRAPE = foliage_xml("grape")
LAWN = foliage_xml("lawn", shown_on_map=False)
DECO = b'<foliageType><foliageLayer><foliageState name="default"/></foliageLayer></foliageType>'

FILL_TYPES = b"""<map><fillTypes>
<fillType name="BARLEY"><economy pricePerLiter="0.313"/></fillType>
<fillType name="MAIZE"><economy pricePerLiter="0.380"/></fillType>
<fillType name="POTATO"><economy pricePerLiter="0.222"/></fillType>
<fillType name="GRAPE"><economy pricePerLiter="0.603"/></fillType>
</fillTypes></map>"""

FRUIT_TYPES = b"""<map><fruitTypes>
<fruitType filename="$data/foliage/barley/barley.xml"/>
<fruitType filename="$data/foliage/maize/maize.xml"/>
<fruitType filename="$data/foliage/potato/potato.xml"/>
</fruitTypes></map>"""

LOADED_FRUIT_TYPES = b"""<fruitTypes>
<fruitType name="BARLEY" shownOnMap="true"/>
<fruitType name="MAIZE" shownOnMap="true"/>
<fruitType name="POTATO" shownOnMap="true"/>
<fruitType name="GRAPE" shownOnMap="true"/>
</fruitTypes>"""

PRECISION_FARMING = b"""<precisionFarming><nitrogenMap><fruitRequirements>
<fruitRequirement fruitTypeName="BARLEY">
    <soil soilTypeIndex="1" targetLevel="120" reduction="100" yieldPotential="0.8"/>
    <soil soilTypeIndex="2" targetLevel="140" reduction="120" yieldPotential="1.0"/>
    <soil soilTypeIndex="3" targetLevel="180" reduction="160" yieldPotential="1.25"/>
    <soil soilTypeIndex="4" targetLevel="120" reduction="100" yieldPotential="0.9"/>
</fruitRequirement>
</fruitRequirements></nitrogenMap></precisionFarming>"""

L10N = b"""<l10n><elements>
<e k="fillType_BARLEY" v="Barley"/>
<e k="fillType_MAIZE" v="Corn"/>
<e k="fillType_POTATO" v="Potatoes"/>
<e k="fillType_GRAPE" v="Grapes"/>
</elements></l10n>"""
