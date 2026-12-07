"""
Pydantic model for a crop's foliageType XML file.
"""

from pydantic import BaseModel, ConfigDict


class FoliageCropModel(BaseModel):
    """
    Parsed data of a crop's foliage XML file (e.g. "foliage/barley/barley.xml").

    Attributes:
        fruit_type: Upper-case fruit type, e.g. "BARLEY".
        name: The fruitType name as written in the XML, e.g. "winterWheat".
        color: Map colour as "#rrggbb", or None if the file has none.
        yield_liters_per_sqm: Harvest yield in litres per square metre, as given by the game.
        seed_liters_per_sqm: Seed usage in litres per square metre, as given by the game.
        needs_rolling: Whether the seeded ground needs rolling.
        root_crop: Whether the crop increases soil density when grown (e.g. potato, maize).
        planted_in: Months planting is allowed, in period order.
        harvested_in: Months the crop is harvest-ready, from the first planting
            month onwards.
    """

    fruit_type: str
    name: str
    color: str | None = None
    yield_liters_per_sqm: float
    seed_liters_per_sqm: float = 0.0
    needs_rolling: bool = False
    root_crop: bool = False
    planted_in: list[str] = []
    harvested_in: list[str] = []

    model_config = ConfigDict(from_attributes=True)

    def crop_values(self) -> dict:
        """
        :return: The values a Crop or MapCrop row takes from this crop, i.e. every field
            but its fruit_type and name.
        """
        return self.model_dump(exclude={"fruit_type", "name"})
