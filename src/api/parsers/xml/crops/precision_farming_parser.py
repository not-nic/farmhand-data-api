"""
Parser for Farming Simulator PrecisionFarming.xml, read for crop nitrogen requirements.
"""

from xml.etree.ElementTree import Element

from src.api.constants import SoilType
from src.api.core.schema.crops.precision_farming import PrecisionFarmingCropModel
from src.api.parsers.xml.base_parser import BaseXmlParser

_SOIL_TYPES = list(SoilType)


class PrecisionFarmingXmlParser(BaseXmlParser[dict[str, PrecisionFarmingCropModel]]):
    """
    Parses a PrecisionFarming.xml file into each fruit type's nitrogen fields.
    """

    def parse(self, content: bytes) -> dict[str, PrecisionFarmingCropModel]:
        """
        :param content: Raw bytes of a PrecisionFarming.xml file, or a map.xml with its own
            <precisionFarming> block (no <nitrogenMap> wrapper there).
        :return: Nitrogen fields by upper-case fruit type, for types with at least one <soil>.
        :raises ParseError: If the content is not valid XML.
        """
        root = self._load(content)
        path = (
            "precisionFarming/fruitRequirements/fruitRequirement"
            if root.tag == "map"
            else "nitrogenMap/fruitRequirements/fruitRequirement"
        )
        results: dict[str, PrecisionFarmingCropModel] = {}
        for element in root.findall(path):
            name = element.get("fruitTypeName")
            model = self._crop_model(element)
            if name and model is not None:
                results[name.upper()] = model
        return results

    @classmethod
    def _crop_model(cls, element: Element) -> PrecisionFarmingCropModel | None:
        """
        :param element: A <fruitRequirement> element.
        :return: Its nitrogen fields, or None if it has no usable <soil> entries.
        """
        targets: dict[str, float] = {}
        potentials: dict[str, float] = {}
        loam_target: float | None = None
        for soil in element.findall("soil"):
            index = cls._to_int(soil.get("soilTypeIndex")) or 0
            if not 1 <= index <= len(_SOIL_TYPES):
                continue
            soil_type = _SOIL_TYPES[index - 1]
            targets[soil_type.value] = cls._to_float(soil.get("targetLevel")) or 0.0
            potentials[soil_type.value] = cls._to_float(soil.get("yieldPotential")) or 0.0
            if soil_type is SoilType.LOAM:
                loam_target = targets[soil_type.value]

        if not targets:
            return None
        return PrecisionFarmingCropModel(
            nitrogen_targets=targets,
            yield_potential=potentials,
            nitrogen_per_kg_ha=loam_target,
        )
