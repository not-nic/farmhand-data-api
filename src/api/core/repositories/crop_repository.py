"""
Crop Repository containing database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from sqlalchemy import func, inspect
from sqlalchemy.orm import Session

from src.api.core.db.models.crops import Crop
from src.api.core.repositories import Repository


class CropRepository(Repository[Crop]):
    """
    Repository for Crop database interactions.
    """

    def __init__(self, db: Session):
        super().__init__(db, Crop)

    def all(self) -> list[Crop]:
        """
        :return: Every crop, ordered by name.
        """
        return self.db.query(self.model).order_by(self.model.name).all()

    def get_by_fruit_type(self, fruit_type: str) -> Crop | None:
        """
        :param fruit_type: A fruit type, ignoring case, e.g. "barley".
        :return: The crop if it exists, else None.
        """
        return (
            self.db.query(self.model)
            .filter(func.lower(self.model.fruit_type) == fruit_type.lower())
            .first()
        )

    def delete_by_fruit_types(self, fruit_types: list[str]) -> None:
        """
        Delete crops by fruit type, without committing.
        :param fruit_types: Upper-case fruit types.
        """
        if fruit_types:
            self.db.query(self.model).filter(self.model.fruit_type.in_(fruit_types)).delete()

    def upsert_all(self, crops: list[Crop]) -> None:
        """
        Upsert crops by fruit_type in one transaction, only updating columns set on each.
        :param crops: Transient Crops holding the new data, including fruit_type.
        """
        for incoming in crops:
            existing = self.get_by_fruit_type(incoming.fruit_type)
            if existing is None:
                self.db.add(incoming)
                self.db.flush()
                continue
            for key, value in inspect(incoming).dict.items():
                if key in self.model.__table__.columns and key != "id":
                    setattr(existing, key, value)
        self.db.commit()
