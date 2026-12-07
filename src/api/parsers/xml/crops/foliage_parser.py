"""
Parser for Farming Simulator foliageType XML files (crop definitions).
"""

from xml.etree.ElementTree import Element

from src.api.core.schema.crops.foliage_xml import FoliageCropModel
from src.api.parsers.xml.base_parser import BaseXmlParser

# Growth periods in canonical (calendar) order, paired with their real-world month.
_PERIODS = (
    ("EARLY_SPRING", "March"),
    ("MID_SPRING", "April"),
    ("LATE_SPRING", "May"),
    ("EARLY_SUMMER", "June"),
    ("MID_SUMMER", "July"),
    ("LATE_SUMMER", "August"),
    ("EARLY_AUTUMN", "September"),
    ("MID_AUTUMN", "October"),
    ("LATE_AUTUMN", "November"),
    ("EARLY_WINTER", "December"),
    ("MID_WINTER", "January"),
    ("LATE_WINTER", "February"),
)
_PERIOD_INDEX = {name: index for index, (name, _) in enumerate(_PERIODS)}
_MONTH_ORDER = {month: index for index, (_, month) in enumerate(_PERIODS)}
# Safety bound on the growth simulation below; real crops settle well within a couple of years.
_MAX_SIMULATION_STEPS = 24


class FoliageXmlParser(BaseXmlParser[FoliageCropModel | None]):
    """
    Parses a crop's foliageType XML into a FoliageCropModel, or None for foliage
    that isn't a sellable crop (lawn, meadow, decorative plants).
    """

    def parse(self, content: bytes) -> FoliageCropModel | None:
        """
        :param content: Raw bytes of a foliageType XML file.
        :return: The parsed crop, or None if it has no <fruitType> or is hidden from the map.
        :raises ParseError: If the content is not valid XML.
        """
        root = self._load(content)
        fruit_type = root.find("fruitType")
        if fruit_type is None or fruit_type.get("shownOnMap", "true").lower() != "true":
            return None

        states = {
            name: state
            for state in root.findall("foliageLayer/foliageState")
            if (name := state.get("name"))
        }
        seasonal = root.find("growth/seasonal")
        periods = seasonal.findall("period") if seasonal is not None else []
        planting_indexes = self._planting_indexes(periods)
        planted_in = self._months(planting_indexes)
        harvested_in = self._simulate_harvest(periods, states, seasonal, planting_indexes)

        return FoliageCropModel(
            fruit_type=fruit_type.get("name", "").upper(),
            name=fruit_type.get("name", ""),
            color=self._color(fruit_type),
            yield_liters_per_sqm=self._to_float(self._attr(fruit_type, "harvest", "litersPerSqm"))
            or 0.0,
            seed_liters_per_sqm=self._to_float(self._attr(fruit_type, "seeding", "litersPerSqm"))
            or 0.0,
            needs_rolling=self._attr(fruit_type, "seeding", "needsRolling") == "true",
            root_crop=self._attr(fruit_type, "soil", "increasesDensity") == "true",
            planted_in=planted_in,
            harvested_in=harvested_in,
        )

    @staticmethod
    def _color(fruit_type: Element) -> str | None:
        """
        :param fruit_type: The <fruitType> element.
        :return: Its default map colour converted from linear to sRGB, as "#rrggbb",
            or None if it has no <mapColors>.
        """
        map_colors = fruit_type.find("mapColors")
        value = map_colors.get("default") if map_colors is not None else None
        if not value:
            return None
        channels = value.split()[:3]
        return "#" + "".join(f"{FoliageXmlParser._to_srgb(float(c)):02x}" for c in channels)

    @staticmethod
    def _to_srgb(linear: float) -> int:
        """
        :param linear: A linear colour channel value.
        :return: The channel converted to sRGB and scaled to 0-255, clamped.
        """
        linear = min(max(linear, 0.0), 1.0)
        srgb = linear * 12.92 if linear <= 0.0031308 else 1.055 * linear ** (1 / 2.4) - 0.055
        return round(min(max(srgb, 0.0), 1.0) * 255)

    @staticmethod
    def _planting_indexes(periods: list[Element]) -> list[int]:
        """
        :param periods: <period> elements under <growth><seasonal>, in canonical order.
        :return: Period indexes with plantingAllowed="true", in period order.
        """
        return [
            index
            for period in periods
            if period.get("plantingAllowed") == "true"
            and (index := _PERIOD_INDEX.get(period.get("name"))) is not None
        ]

    @staticmethod
    def _months(indexes: list[int]) -> list[str]:
        """
        :param indexes: Period indexes, in period order.
        :return: Their months, deduplicated, keeping the first occurrence's order.
        """
        months: list[str] = []
        for index in indexes:
            month = _PERIODS[index][1]
            if month not in months:
                months.append(month)
        return months

    @staticmethod
    def _period_updates(periods: list[Element]) -> list[dict[str, str]]:
        """
        :param periods: <period> elements under <growth><seasonal>, in canonical order.
        :return: For each of the 12 periods (by index), its startState -> endState
            updates. A period applies at most one update per start state (the first
            one listed); updates aren't chained within a period.
        """
        updates: list[dict[str, str]] = [{} for _ in range(12)]
        for period in periods:
            index = _PERIOD_INDEX.get(period.get("name"))
            if index is None:
                continue
            for update in period.findall("update"):
                start, end = update.get("startState"), update.get("endState")
                if start and end:
                    updates[index].setdefault(start, end)
        return updates

    @staticmethod
    def _sown_state(updates: list[dict[str, str]], seasonal: Element | None) -> str:
        """
        :param updates: Each period's startState -> endState updates.
        :param seasonal: The <seasonal> element, or None.
        :return: The state a newly-planted crop starts in: "invisible" if any period
            updates out of it, else the <seasonal initialState>, else "invisible".
            Some crops (e.g. potato) declare a misleading initialState used only to
            seed existing fields, while still growing from "invisible" once planted.
        """
        if any("invisible" in period for period in updates):
            return "invisible"
        return (seasonal.get("initialState") if seasonal is not None else None) or "invisible"

    @classmethod
    def _simulate_harvest(
        cls,
        periods: list[Element],
        states: dict[str, Element],
        seasonal: Element | None,
        planting_indexes: list[int],
    ) -> list[str]:
        """
        Simulate growth from each planting period to work out which months a crop
        is harvest-ready.

        :param periods: <period> elements under <growth><seasonal>.
        :param states: foliageState elements by name.
        :param seasonal: The <seasonal> element, or None.
        :param planting_indexes: Period indexes with plantingAllowed="true".
        :return: Harvest-ready months, ordered by the smallest step at which each
            was reached. Empty if the crop is never ready within
            _MAX_SIMULATION_STEPS of any planting period.
        """
        harvest_ready = {
            name
            for name, state in states.items()
            if state.get("isHarvestReady") == "true" or state.get("isPreparable") == "true"
        }
        updates = cls._period_updates(periods)
        sown = cls._sown_state(updates, seasonal)

        month_steps: dict[str, int] = {}
        for start in planting_indexes:
            state = sown
            index = start
            ready = False
            for step in range(1, _MAX_SIMULATION_STEPS + 1):
                state = updates[index].get(state, state)
                index = (index + 1) % 12
                is_ready = state in harvest_ready
                is_withered = states.get(state, {}).get("isWithered") == "true"

                if is_ready:
                    ready = True
                    month = _PERIODS[index][1]
                    if month not in month_steps or step < month_steps[month]:
                        month_steps[month] = step
                elif ready or is_withered:
                    break

        return [
            month
            for month, _ in sorted(
                month_steps.items(), key=lambda item: (item[1], _MONTH_ORDER[item[0]])
            )
        ]
