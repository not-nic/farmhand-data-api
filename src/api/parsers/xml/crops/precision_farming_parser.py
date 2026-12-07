"""
Parser for Farming Simulator PrecisionFarming.xml, read for crop nitrogen
requirements and seed rates.
"""

from xml.etree.ElementTree import Element

from src.api.constants import PrecisionFarmingPath, SeedRateLevel, SoilType
from src.api.core.logger import logger
from src.api.core.schema.crops import SeedRateModel
from src.api.core.schema.crops.precision_farming import PrecisionFarmingCropModel
from src.api.parsers.xml.base_parser import BaseXmlParser

_SOIL_TYPES: list[SoilType] = list(SoilType)


class PrecisionFarmingXmlParser(BaseXmlParser[dict[str, PrecisionFarmingCropModel]]):
    """
    Parses a PrecisionFarming.xml file into each fruit type's nitrogen and
    seed rate fields.
    """

    def parse(self, content: bytes) -> dict[str, PrecisionFarmingCropModel]:
        """
        :param content: Raw bytes of a PrecisionFarming.xml file, or a map.xml with its own
            <precisionFarming> block.
        :return: Precision Farming fields by upper-case fruit type, for fruit types with
            usable nitrogen requirements, seed rates, or both.
        :raises ParseError: If the content is not valid XML.
        """
        root = self._load(content)
        is_map = root.tag == "map"
        nitrogen_path = (
            PrecisionFarmingPath.MAP_NITROGEN if is_map else PrecisionFarmingPath.BASE_NITROGEN
        )
        seed_rate_path = (
            PrecisionFarmingPath.MAP_SEED_RATES if is_map else PrecisionFarmingPath.BASE_SEED_RATES
        )

        nitrogen = {
            name.upper(): model
            for element in root.findall(nitrogen_path)
            if (name := element.get("fruitTypeName"))
            and (model := self._nitrogen_model(element)) is not None
        }
        seed_rates = {
            name.upper(): rates
            for element in root.findall(seed_rate_path)
            if (name := element.get("name"))
            and (rates := self._seed_rates(element, name)) is not None
        }
        return {
            fruit_type: nitrogen.get(fruit_type, PrecisionFarmingCropModel()).model_copy(
                update={"seed_rates": seed_rates.get(fruit_type)}
            )
            for fruit_type in nitrogen.keys() | seed_rates.keys()
        }

    @classmethod
    def _nitrogen_model(cls, element: Element) -> PrecisionFarmingCropModel | None:
        """
        :param element: A <fruitRequirement> element.
        :return: Its nitrogen fields, or None if it has no usable <soil> entries.
        """
        targets: dict[SoilType, float] = {}
        potentials: dict[SoilType, float] = {}
        for soil in element.findall("soil"):
            soil_type = cls._soil_type(soil.get("soilTypeIndex"))
            if soil_type is None:
                continue
            targets[soil_type] = cls._to_float(soil.get("targetLevel")) or 0.0
            potentials[soil_type] = cls._to_float(soil.get("yieldPotential")) or 0.0

        if not targets:
            return None
        return PrecisionFarmingCropModel(
            nitrogen_targets=targets,
            yield_potential=potentials,
            nitrogen_per_kg_ha=targets.get(SoilType.LOAM),
        )

    @classmethod
    def _seed_rates(cls, element: Element, name: str) -> dict[str, SeedRateModel] | None:
        """
        :param element: A seedRateMap <fruitType> element.
        :param name: Its fruit type name, for logging.
        :return: Seed rates by level, or None if it has no <seedRates>, or its rates/usages
            aren't one number per level (logged as a warning).
        """
        seed_rates = element.find("seedRates")
        if seed_rates is None:
            return None

        rates = cls._per_level(seed_rates.get("rates"))
        usages = cls._per_level(seed_rates.get("usages"))
        if rates is None or usages is None:
            logger.warning(
                "[PrecisionFarmingXml-Parser]: Malformed seedRates for '%s', skipped.", name
            )
            return None

        yields_by_soil = cls._seed_rate_yields(element, name)
        return {
            level: SeedRateModel(
                seeds_per_sqm=rates[index],
                liters_per_sqm=usages[index],
                yield_potential={soil: values[index] for soil, values in yields_by_soil.items()},
            )
            for index, level in enumerate(SeedRateLevel)
        }

    @classmethod
    def _seed_rate_yields(cls, element: Element, name: str) -> dict[SoilType, list[float]]:
        """
        :param element: A seedRateMap <fruitType> element.
        :param name: Its fruit type name, for logging.
        :return: Yield multipliers (one per level) by soil type, skipping soil types with
            an unknown index or the wrong number of values (logged as a warning).
        """
        yields_by_soil: dict[SoilType, list[float]] = {}
        for soil in element.findall("soilTypes/soilType"):
            soil_type = cls._soil_type(soil.get("index"))
            if soil_type is None:
                continue
            values = cls._per_level(soil.get("yields"))
            if values is None:
                logger.warning(
                    "[PrecisionFarmingXml-Parser]: Malformed seed rate yields for '%s' "
                    "soil '%s', skipped.",
                    name,
                    soil_type,
                )
                continue
            yields_by_soil[soil_type] = values
        return yields_by_soil

    @classmethod
    def _soil_type(cls, index: str | None) -> SoilType | None:
        """
        :param index: A 1-based soil type index, e.g. "3".
        :return: The soil type, or None if missing or out of range.
        """
        number = cls._to_int(index) or 0
        return _SOIL_TYPES[number - 1] if 1 <= number <= len(_SOIL_TYPES) else None

    @classmethod
    def _per_level(cls, value: str | None) -> list[float] | None:
        """
        :param value: Space-separated numbers, one per seed rate level, e.g. "180 300 420".
        :return: The numbers, or None if missing, not numeric, or not one per level.
        """
        parts = (value or "").split()
        numbers = [number for part in parts if (number := cls._to_float(part)) is not None]
        if len(parts) != len(SeedRateLevel) or len(numbers) != len(parts):
            return None
        return numbers
