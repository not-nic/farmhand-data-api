"""
Map Repository containing map database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from datetime import datetime

from sqlalchemy import and_, exists, func, select
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session, aliased, joinedload

from src.api.constants import AssetType, FarmhandMapFilters, IngestionStatus
from src.api.core.db.models import Map
from src.api.core.db.models.assets import Asset
from src.api.core.db.models.maps import Farmland, MapInformation
from src.api.core.db.models.mods import ModDescription
from src.api.core.repositories import Repository


class MapRepository(Repository[Map]):
    """
    Map Repository for interaction with the DB
    """

    def __init__(self, db: Session):
        super().__init__(db, Map)

    def get_maps(self) -> list[Map]:
        """
        Get all maps with their related data for the API.
        :return: (list) of maps.
        """
        return (
            self.db.query(self.model)
            .options(
                joinedload(self.model.mod_description),
                joinedload(self.model.dependencies),
                joinedload(self.model.assets),
                joinedload(self.model.changelogs),
                joinedload(self.model.information),
            )
            .all()
        )

    def get_by_status(self, status: IngestionStatus) -> list[Map]:
        """
        Retrieve a list of maps for a given ingestion status enum, e.g. PENDING, DOWNLOADED.
        :param status: The ingestion status to retrieve.
        :return: (list) A list of maps with a matching status.
        """
        return self.db.query(self.model).filter(self.model.ingestion_status == status).all()

    def get_with_data_uri(self) -> list[Map]:
        """
        Get all maps that currently have a data_uri.
        :return: (list) of maps with a valid data_uri.
        """
        return self.db.query(self.model).filter(self.model.data_uri.isnot(None)).all()

    def get_stalled(self, ingestion_status: IngestionStatus, stalled_before: datetime) -> list[Map]:
        """
        Get all maps that are stalled for a given ingest_status, and stalled 'threshold'
        :param ingestion_status: (IngestionStatus) The ingestion stage.
        :param stalled_before: (datetime) a datetime value to decide what's 'stalled'.
        :return: (list) A list of maps that are in a stalled state.
        """
        return (
            self.db.query(self.model)
            .filter(
                self.model.ingestion_status == ingestion_status,
                self.model.ingestion_updated_at < stalled_before,
            )
            .all()
        )

    PREVIEWABLE_STATUSES = (IngestionStatus.PARSED, IngestionStatus.COMPLETE)

    def get_previews(
        self,
        category: FarmhandMapFilters | None = None,
    ) -> list[Row]:
        """
        Get a preview row for every parsed map that has farmlands.

        :param category: (Optional) restrict to a single map category.
        :return: (list) rows of (Map, tagline, width, height, icon_uri, overview_uri,
            farmland_count, starting_farmland_count), ordered by name.
        """
        farmland_count = (
            select(func.count(Farmland.id))
            .where(Farmland.map_id == self.model.id)
            .correlate(self.model)
            .scalar_subquery()
        )
        starting_farmland_count = (
            select(func.count(Farmland.id))
            .where(Farmland.map_id == self.model.id, Farmland.default.is_(True))
            .correlate(self.model)
            .scalar_subquery()
        )

        icon_asset = aliased(Asset)
        overview_asset = aliased(Asset)

        query = (
            self.db.query(
                self.model,
                ModDescription.tagline,
                MapInformation.width,
                MapInformation.height,
                icon_asset.asset_uri,
                overview_asset.asset_uri,
                farmland_count.label("farmland_count"),
                starting_farmland_count.label("starting_farmland_count"),
            )
            .outerjoin(ModDescription, ModDescription.map_id == self.model.id)
            .outerjoin(MapInformation, MapInformation.map_id == self.model.id)
            .outerjoin(
                icon_asset,
                and_(
                    icon_asset.map_id == self.model.id,
                    icon_asset.asset_type == AssetType.ICON,
                ),
            )
            .outerjoin(
                overview_asset,
                and_(
                    overview_asset.map_id == self.model.id,
                    overview_asset.asset_type == AssetType.OVERVIEW,
                ),
            )
            # The pipeline currently stops at PARSED, so treat it as usable.
            .filter(self.model.ingestion_status.in_(self.PREVIEWABLE_STATUSES))
            .filter(exists().where(Farmland.map_id == self.model.id))
        )

        if category is not None:
            query = query.filter(self.model.category == category.value)

        return query.order_by(self.model.name).all()
