"""
Python module containing a 'map' builder component to compute the Precision
Farming soil types for each farmland within a given map.
"""

import time

import numpy as np
from botocore.exceptions import ClientError
from sqlalchemy.orm import Session

from src.api.builder.base_layer_builder import (
    FARMLANDS_LAYER_KEY,
    SOIL_MAP_LAYER_KEY,
    BaseMapLayerBuilder,
)
from src.api.constants import SoilType
from src.api.core.db.models import Farmland, Map
from src.api.core.exceptions import LayerNotReadyError, MapBuilderError
from src.api.core.logger import logger
from src.api.core.repositories.farmland_repository import FarmlandRepository
from src.api.core.schema.mods.i3d import I3dModel


class SoilMapBuilder(BaseMapLayerBuilder):
    """
    Class to create a soil type composition for each farmland within a
    given map using a converted 'infoLayer_soilMap.grle'.
    """

    # The soil map has no Option list in the i3d, its values are fixed.
    SOIL_TYPE_KEYS: dict[int, str] = {
        value: soil_type.value for value, soil_type in enumerate(SoilType)
    }

    def __init__(self, db: Session) -> None:
        super().__init__(db)
        self.farmland_repository = FarmlandRepository(db)

    def get_pending_map_ids(self) -> set[int]:
        """
        Get the ids of every map with farmlands awaiting soil types.
        :return: Set of map ids awaiting processing.
        """
        pending: list[Farmland] = self.farmland_repository.get_pending_soil_types()
        return {farmland.map_id for farmland in pending}

    def process_map(self, map_obj: Map, parsed_i3d: I3dModel | None) -> None:
        """
        Compute and persist soil type composition for a given map. Maps
        without a soil map get an empty composition.

        :param map_obj: (Map) The map to process.
        :param parsed_i3d: (I3dModel) Unused, the soil map has no Option list.
        """
        map_id = map_obj.id
        farmlands: list[Farmland] = [
            f for f in self.farmland_repository.get_pending_soil_types() if f.map_id == map_id
        ]

        if not farmlands:
            return

        if not self.info_layer_repository.get_by_map_and_key(map_id, SOIL_MAP_LAYER_KEY):
            logger.info("[%s]: Map %d has no soil map.", self.name, map_id)
            for farmland in farmlands:
                self.farmland_repository.update(farmland, soil_types={})
            return

        started_at: float = time.perf_counter()

        try:
            composition = self._compute_composition(map_id)
        except LayerNotReadyError as exc:
            logger.debug("[%s]: Skipping map %d — %s", self.name, map_id, exc)
            return
        except ClientError as exc:
            raise MapBuilderError(
                f"{self.name} failed to fetch a layer for map {map_id}."
            ) from exc

        found_count: int = 0
        for farmland in farmlands:
            soil_types: dict[str, float] = composition.get(farmland.number) or {}
            self.farmland_repository.update(farmland, soil_types=soil_types)
            found_count += bool(soil_types)

        elapsed: float = time.perf_counter() - started_at
        logger.info(
            "[%s]: Map %d — %d/%d farmland(s) soil types computed in %.2fs.",
            self.name,
            map_id,
            found_count,
            len(farmlands),
            elapsed,
        )

    def _compute_composition(self, map_id: int) -> dict[int, dict[str, float]]:
        """
        Calculate what percentage of each farmland is covered by each soil type.

        :param map_id: (int) The map to process.
        :return: (dict) {farmland_number: {soil_type: percentage}}
        """
        farmlands_pixels = self._load_layer_pixels(map_id, FARMLANDS_LAYER_KEY)
        soil_pixels: np.ndarray = self._match_shape(
            self._load_layer_pixels(map_id, SOIL_MAP_LAYER_KEY), farmlands_pixels
        )

        return self._composition(farmlands_pixels, soil_pixels, self.SOIL_TYPE_KEYS)
