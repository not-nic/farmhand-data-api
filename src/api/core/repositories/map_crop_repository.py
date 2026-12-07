"""
Repository for MapCrop database interactions.
"""

from sqlalchemy.orm import Session

from src.api.core.db.models.maps.map_crop import MapCrop
from src.api.core.repositories import Repository


class MapCropRepository(Repository[MapCrop]):
    """
    Repository for MapCrop database interactions.
    """

    def __init__(self, db: Session):
        super().__init__(db, MapCrop)

    def get_by_map_id(self, map_id: int) -> list[MapCrop]:
        """
        Get all resolved crops for a given map.
        :param map_id: The map ID to look up.
        :return: List of MapCrop, empty if the map has none.
        """
        return self.db.query(self.model).filter(self.model.map_id == map_id).all()

    def set_crops(self, map_id: int, crops: list[MapCrop]) -> list[MapCrop]:
        """
        Replace all resolved crops of a map.
        :param map_id: The map to update, set on each new row.
        :param crops: New MapCrop rows, map_id is assigned here.
        :return: The newly created MapCrop rows.
        """
        self.db.query(self.model).filter(self.model.map_id == map_id).delete()
        for crop in crops:
            crop.map_id = map_id
        self.db.add_all(crops)
        self.db.commit()
        return crops
