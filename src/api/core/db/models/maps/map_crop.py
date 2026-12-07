"""
SQLAlchemy model for a crop resolved for a specific map.
"""

from typing import TYPE_CHECKING
from uuid import uuid7

from sqlalchemy import (
    JSON,
    UUID,
    Boolean,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from src.api.core.db.models.crops import Crop
    from src.api.core.db.models.maps import Map

from src.api.constants import MapCropOrigin
from src.api.core.db.models._model_base import SqlAlchemyBase


class MapCrop(SqlAlchemyBase):
    """
    Database model for a crop as resolved for a specific map, combining its
    catalogue data with any map-authored foliage, fill type and Precision
    Farming overrides.

    Attributes:
        id: UUID7 primary key.
        map_id: Foreign key to the parent Map.
        crop_id: Foreign key to the matching catalogue Crop, or None for a custom crop.
        origin: Where the resolved data came from (base, override or custom).
        fruit_type: Upper-case fruit type, e.g. "BARLEY".
        name: The crop's display name.
        config_path: The foliage XML path as written in the map's fruitTypes file.
        color: Map colour as "#rrggbb", or None.
        yield_liters_per_sqm: Harvest yield in litres per square metre.
        seed_liters_per_sqm: Seed usage in litres per square metre.
        price_per_liter: Base sale price per litre, or None.
        needs_rolling: Whether the seeded ground needs rolling.
        root_crop: Whether the crop increases soil density when grown.
        planted_in: Months planting is allowed.
        harvested_in: Months the crop becomes harvest-ready.
        nitrogen_targets: Precision Farming nitrogen target per soil type, or None.
        yield_potential: Precision Farming yield potential per soil type, or None.
        nitrogen_per_kg_ha: Nitrogen target on loam soil, or None.
        seed_rates: Precision Farming seed rates by level ("low", "medium", "high"), or None.

    Unique on (map_id, fruit_type). Required fields when creating a new row:
    map_id, origin, fruit_type, name, config_path, yield_liters_per_sqm.
    """

    __tablename__ = "map_crops"
    __table_args__ = (UniqueConstraint("map_id", "fruit_type"),)

    id: Mapped[UUID] = mapped_column(UUID, primary_key=True, default=uuid7)
    map_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("maps.id", ondelete="CASCADE"), nullable=False, index=True
    )
    crop_id: Mapped[UUID | None] = mapped_column(
        UUID, ForeignKey("crops.id", ondelete="SET NULL"), nullable=True
    )
    origin: Mapped[MapCropOrigin] = mapped_column(
        Enum(MapCropOrigin, native_enum=False, length=10), nullable=False
    )

    fruit_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    config_path: Mapped[str] = mapped_column(String(255), nullable=False)
    color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    yield_liters_per_sqm: Mapped[float] = mapped_column(Float, nullable=False)
    seed_liters_per_sqm: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    price_per_liter: Mapped[float | None] = mapped_column(Float, nullable=True)
    needs_rolling: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    root_crop: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    planted_in: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    harvested_in: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    nitrogen_targets: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    yield_potential: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    nitrogen_per_kg_ha: Mapped[float | None] = mapped_column(Float, nullable=True)
    seed_rates: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    map: Mapped[Map] = relationship("Map", back_populates="crops")
    crop: Mapped[Crop | None] = relationship("Crop", lazy="joined")
