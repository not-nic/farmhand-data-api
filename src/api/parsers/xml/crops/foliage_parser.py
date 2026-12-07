"""
Parser for Farming Simulator foliage XML files.
"""

from collections.abc import Iterator
from itertools import dropwhile, islice, takewhile
from xml.etree.ElementTree import Element

from src.api.constants import GROWTH_PERIOD_MONTHS, MAX_GROWTH_SIMULATION_STEPS
from src.api.core.schema.crops.foliage_xml import FoliageCropModel
from src.api.parsers.xml.base_parser import BaseXmlParser


class FoliageXmlParser(BaseXmlParser[FoliageCropModel | None]):
    """
    Parses a crop's foliage XML.
    """

    PERIOD_INDEX = {name: index for index, (name, _) in enumerate(GROWTH_PERIOD_MONTHS)}

    def parse(self, content: bytes) -> FoliageCropModel | None:
        """
        :param content: The foliage XML.
        :return: The crop, or None if the file isn't a crop or it's hidden from the map.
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
        updates = self._period_updates(periods)
        planting = self._planting_indexes(periods)
        harvest = self._harvest_indexes(
            updates, states, self._sown_state(updates, seasonal), planting
        )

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
            planted_in=self._months(planting),
            harvested_in=self._months(harvest),
        )

    @staticmethod
    def _color(fruit_type: Element) -> str | None:
        """
        :param fruit_type: The <fruitType> element.
        :return: The map colour as "#rrggbb", or None if there isn't one.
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
        :param linear: A linear colour channel, 0-1.
        :return: The sRGB channel, 0-255.
        """
        linear = min(max(linear, 0.0), 1.0)
        srgb = linear * 12.92 if linear <= 0.0031308 else 1.055 * linear ** (1 / 2.4) - 0.055
        return round(min(max(srgb, 0.0), 1.0) * 255)

    @classmethod
    def _planting_indexes(cls, periods: list[Element]) -> list[int]:
        """
        :param periods: The <period> elements.
        :return: Indexes of the periods that allow planting.
        """
        return [
            index
            for period in periods
            if period.get("plantingAllowed") == "true"
            and (index := cls.PERIOD_INDEX.get(period.get("name"))) is not None
        ]

    @staticmethod
    def _months(indexes: list[int]) -> list[str]:
        """
        :param indexes: Period indexes.
        :return: Their months.
        """
        return [GROWTH_PERIOD_MONTHS[index][1] for index in indexes]

    @classmethod
    def _period_updates(cls, periods: list[Element]) -> list[dict[str, str]]:
        """
        :param periods: The <period> elements.
        :return: Each period's growth updates, startState -> endState, by period index.
        """
        updates: list[dict[str, str]] = [{} for _ in range(12)]
        for period in periods:
            index = cls.PERIOD_INDEX.get(period.get("name"))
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
        :param updates: Each period's growth updates.
        :param seasonal: The <seasonal> element, or None.
        :return: The state a crop starts in when it's planted.
        """
        # Potato's initialState is for pre-planted fields; once sown it grows from "invisible".
        if any("invisible" in period for period in updates):
            return "invisible"
        return (seasonal.get("initialState") if seasonal is not None else None) or "invisible"

    @staticmethod
    def _grow(updates: list[dict[str, str]], state: str, index: int) -> Iterator[tuple[int, str]]:
        """
        :param updates: Each period's growth updates.
        :param state: The crop's starting state.
        :param index: The starting period.
        :return: The crop's (period, state) at the start of each following period, forever.
        """
        while True:
            state = updates[index].get(state, state)
            index = (index + 1) % len(updates)
            yield index, state

    @classmethod
    def _harvest_indexes(
        cls,
        updates: list[dict[str, str]],
        states: dict[str, Element],
        sown: str,
        planting_indexes: list[int],
    ) -> list[int]:
        """
        Grow the crop from each planting period to find when it can be harvested.
        :param updates: Each period's growth updates.
        :param states: The <foliageState> elements, by name.
        :param sown: The state a crop starts in when it's planted.
        :param planting_indexes: Indexes of the periods that allow planting.
        :return: Indexes of the periods the crop can be harvested in.
        """
        ready = {
            name
            for name, state in states.items()
            if "true" in (state.get("isHarvestReady"), state.get("isPreparable"))
        }
        stop = ready | {name for name, state in states.items() if state.get("isWithered") == "true"}

        harvest: set[int] = set()
        for start in planting_indexes:
            run = islice(cls._grow(updates, sown, start), MAX_GROWTH_SIMULATION_STEPS)
            run = dropwhile(lambda step: step[1] not in stop, run)
            harvest.update(index for index, _ in takewhile(lambda step: step[1] in ready, run))

        first = planting_indexes[0] if planting_indexes else 0
        return sorted(harvest, key=lambda index: (index - first) % len(updates))
