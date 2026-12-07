"""
Python module containing the crop database model.
"""

from uuid import uuid7

from sqlalchemy import JSON, UUID, Boolean, Float, String
from sqlalchemy.orm import Mapped, mapped_column

from src.api.core.db.models._model_base import SqlAlchemyBase


class Crop(SqlAlchemyBase):
    """
    Database model for a Farming Simulator crop, ingested from a crop bundle.

    Attributes:
        id: UUID7 primary key.
        fruit_type: Upper-case fruit type, e.g. "BARLEY".
        name: The crop's display name.
        config_path: Path to the foliage XML, e.g. "foliage/barley/barley.xml".
        color: Map colour as a Hex value, or None.
        yield_liters_per_sqm: Harvest yield in litres per square metre, as given by the game.
        seed_liters_per_sqm: Seed usage in litres per square metre, as given by the game.
        price_per_liter: Base sale price per litre, or None if the crop has no fillType economy.
        needs_rolling: Whether the seeded ground needs rolling.
        root_crop: Whether the crop increases soil density when grown.
        planted_in: Months planting is allowed.
        harvested_in: Months the crop becomes harvest-ready.
        nitrogen_targets: Precision Farming nitrogen target per soil type, or None.
        yield_potential: Precision Farming yield potential per soil type, or None.
        nitrogen_per_kg_ha: Nitrogen target on loam soil, or None.
        seed_rates: Precision Farming seed rates by level ("low", "medium", "high"), or None.
        default_crop: Whether the crop is in a map's default fruit type list.

    Required fields when creating a new crop: fruit_type, name, config_path, yield_liters_per_sqm.
    """

    __tablename__ = "crops"

    id: Mapped[UUID] = mapped_column(UUID, primary_key=True, default=uuid7)
    fruit_type: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)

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
    default_crop: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
