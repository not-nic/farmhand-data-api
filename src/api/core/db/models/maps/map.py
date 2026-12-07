"""
Python module containing the map database model.
"""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from src.api.core.db.models.assets import Asset
    from src.api.core.db.models.maps import Farmland, InfoLayer, MapCrop, MapInformation, MapVehicle
    from src.api.core.db.models.mods import ChangeLog, Dependency, ModDescription

from src.api.constants import IngestionStatus
from src.api.core.db.models._model_base import SqlAlchemyBase


class Map(SqlAlchemyBase):
    """
    Database Model for a ModHub Map.

    Attributes:
        id: the ModHub ID of the Map.
        name: The Map name.
        category: The category on ModHub the map is in.
        author: The Author of the map.
        release_date: The date the map was released.
        created_at: timestamp the map was created.
        zip_filename: the zip filename of the map.
        data_uri: the URI location of where this is saved in S3 / MinIO.

    Required fields when creating a new map: id and name.
    """

    __tablename__ = "maps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=True, index=True)
    author: Mapped[str] = mapped_column(String(100), nullable=True)
    release_date: Mapped[str] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, nullable=False)
    version: Mapped[str] = mapped_column(String(50), default="1.0.0.0", nullable=False)
    zip_filename: Mapped[str] = mapped_column(String(100), nullable=True)
    data_uri: Mapped[str] = mapped_column(String(255), nullable=True)

    ingestion_status: Mapped[IngestionStatus] = mapped_column(
        Enum(IngestionStatus, native_enum=False, length=20),
        default=IngestionStatus.PENDING,
        nullable=False,
        index=True
    )
    ingestion_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    ingestion_updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.now,
        onupdate=datetime.now,
        nullable=False
    )

    mod_description: Mapped[ModDescription | None] = relationship(
        "ModDescription", back_populates="map", uselist=False
    )

    dependencies: Mapped[list[Dependency]] = relationship(
        "Dependency", secondary="map_dependencies"
    )

    assets: Mapped[list[Asset]] = relationship(
        "Asset", back_populates="map", cascade="all, delete-orphan"
    )

    changelogs: Mapped[list[ChangeLog]] = relationship(
        "ChangeLog", back_populates="map", cascade="all, delete-orphan"
    )

    information: Mapped[MapInformation | None] = relationship(
        "MapInformation", back_populates="map", uselist=False
    )

    info_layers: Mapped[list[InfoLayer]] = relationship(
        "InfoLayer", back_populates="map", cascade="all, delete-orphan"
    )

    farmlands: Mapped[list[Farmland]] = relationship(
        "Farmland", back_populates="map", cascade="all, delete-orphan"
    )

    vehicles: Mapped[list[MapVehicle]] = relationship(
        "MapVehicle", back_populates="map", cascade="all, delete-orphan"
    )

    crops: Mapped[list[MapCrop]] = relationship(
        "MapCrop", back_populates="map", cascade="all, delete-orphan", order_by="MapCrop.name"
    )
