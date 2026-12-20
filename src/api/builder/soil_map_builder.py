"""
Python module containing a 'map' builder component to compute the Precision
Farming soil types for each farmland within a given map.
"""

import time
from dataclasses import dataclass

import cv2
import numpy as np
from botocore.exceptions import ClientError
from sqlalchemy.orm import Session

from src.api.builder.base_layer_builder import (
    FARMLANDS_LAYER_KEY,
    SOIL_MAP_LAYER_KEY,
    BaseMapLayerBuilder,
)
from src.api.constants import SoilMapSource, SoilType
from src.api.core.config import settings
from src.api.core.db.models import Farmland, Map
from src.api.core.exceptions import LayerNotReadyError, MapBuilderError
from src.api.core.logger import logger
from src.api.core.repositories.farmland_repository import FarmlandRepository
from src.api.core.repositories.map_information_repository import MapInformationRepository
from src.api.core.schema.maps.farmlands import Polygon, SoilZones
from src.api.core.schema.mods.i3d import I3dModel
from src.api.services.aws.aws_service import AwsService


@dataclass
class AlignedSoilMap:
    """
    The farmlands layer with the soil types resized to match it pixel for pixel.
    """

    farmlands: np.ndarray
    soil_types: np.ndarray


class SoilMapBuilder(BaseMapLayerBuilder):
    """
    Class to create a soil type composition, and the zones each soil type
    covers, for each farmland within a given map using a converted 'infoLayer_soilMap.grle', falling back to
    Precision Farming's generic soil map when the map has none.
    """

    # The soil map has no Option list in the i3d, its values are fixed.
    SOIL_TYPE_KEYS: dict[int, str] = {
        value: soil_type.value for value, soil_type in enumerate(SoilType)
    }

    # Soil type is channels 0-1, channel 2 is Precision Farming's cover flag.
    SOIL_TYPE_MASK = 0b11

    # Precision Farming's default soil map, used when a map's own is missing.
    GENERIC_SOIL_MAP_KEY = "precision-farming-soil-maps/generic.png"

    def __init__(self, db: Session) -> None:
        super().__init__(db)
        self.farmland_repository = FarmlandRepository(db)
        self.map_information_repository = MapInformationRepository(db)
        self.resources_bucket = AwsService(bucket_name=settings.AWS_S3_RESOURCES_BUCKET_NAME)
        self._generic_pixels: np.ndarray | None = None

    def get_pending_map_ids(self) -> set[int]:
        """
        Get the ids of every map with farmlands awaiting soil types.
        :return: Set of map ids awaiting processing.
        """
        pending: list[Farmland] = self.farmland_repository.get_pending_soil_types()
        return {farmland.map_id for farmland in pending}

    def process_map(self, map_obj: Map, parsed_i3d: I3dModel | None) -> None:
        """
        Compute and persist soil type composition and zones for a given map. Maps
        without a soil map use Precision Farming's generic one, as the game does.

        :param map_obj: (Map) The map to process.
        :param parsed_i3d: (I3dModel) Unused, the soil map has no Option list.
        """
        map_id = map_obj.id
        farmlands: list[Farmland] = [
            f for f in self.farmland_repository.get_pending_soil_types() if f.map_id == map_id
        ]

        if not farmlands:
            return

        started_at: float = time.perf_counter()

        try:
            source, soil_pixels = self._load_soil_map(map_obj)
            aligned = self._align_soil_map(map_id, soil_pixels)
        except LayerNotReadyError as exc:
            logger.debug("[%s]: Skipping map %d — %s", self.name, map_id, exc)
            return
        except ClientError as exc:
            raise MapBuilderError(f"{self.name} failed to fetch a layer for map {map_id}.") from exc

        composition = self._compute_composition(aligned)
        zones = self._compute_zones(aligned, {f.number for f in farmlands}, map_obj)

        found_count: int = 0
        for farmland in farmlands:
            soil_types: dict[str, float] = composition.get(farmland.number) or {}
            soil_zones = None if zones is None else zones.get(farmland.number, {})
            self.farmland_repository.update(farmland, soil_types=soil_types, soil_zones=soil_zones)
            found_count += bool(soil_types)

        if map_obj.information:
            self.map_information_repository.update(map_obj.information, soil_map_source=source)

        elapsed: float = time.perf_counter() - started_at
        soil_map: str = "a custom" if source is SoilMapSource.MAP else f"the {source.value}"
        logger.info(
            "[%s]: Map %d — %d/%d farmland(s) soil types assigned from %s soil map in %.2fs.",
            self.name,
            map_id,
            found_count,
            len(farmlands),
            soil_map,
            elapsed,
        )

    def _load_soil_map(self, map_obj: Map) -> tuple[SoilMapSource, np.ndarray]:
        """
        Load the map's soil map layer, or the generic soil map if it has none.

        :param map_obj: (Map) The map to load a soil map for.
        :raises LayerNotReadyError: If the soil map isn't ingested or uploaded yet.
        :return: (tuple) The soil map's source and its pixels.
        """
        map_id = map_obj.id
        layer = self.info_layer_repository.get_by_map_and_key(map_id, SOIL_MAP_LAYER_KEY)

        if not layer:
            return SoilMapSource.GENERIC, self._load_generic_pixels()

        # Base game soil maps are shared resources, with no .grle of their own.
        source = SoilMapSource.MAP if layer.grle_filename else SoilMapSource.BASE_GAME
        return source, self._load_layer_pixels(map_id, SOIL_MAP_LAYER_KEY)

    def _load_generic_pixels(self) -> np.ndarray:
        """
        Load the generic soil map once from the resources bucket.

        :raises LayerNotReadyError: If the generic soil map hasn't been uploaded.
        :return: (np.ndarray) The generic soil map's pixels.
        """
        if self._generic_pixels is None:
            try:
                content = self.resources_bucket.get_content_from_uri(
                    self.resources_bucket.build_uri(self.GENERIC_SOIL_MAP_KEY)
                )
            except self.resources_bucket.s3.exceptions.NoSuchKey as exc:
                raise LayerNotReadyError(
                    f"generic soil map '{self.GENERIC_SOIL_MAP_KEY}' not uploaded."
                ) from exc

            self._generic_pixels = self._load_pixels(content)

        return self._generic_pixels

    def _align_soil_map(self, map_id: int, soil_pixels: np.ndarray) -> AlignedSoilMap:
        """
        Resize the soil map's soil types to the farmlands layer's resolution.

        :param map_id: (int) The map to process.
        :param soil_pixels: (np.ndarray) The soil map's pixels.
        :return: (AlignedSoilMap) The farmlands layer and its matching soil types.
        """
        farmlands_pixels = self._load_layer_pixels(map_id, FARMLANDS_LAYER_KEY)
        soil_types: np.ndarray = self._match_shape(
            soil_pixels & self.SOIL_TYPE_MASK, farmlands_pixels
        )

        return AlignedSoilMap(farmlands=farmlands_pixels, soil_types=soil_types)

    def _compute_composition(self, aligned: AlignedSoilMap) -> dict[int, dict[str, float]]:
        """
        Calculate what percentage of each farmland is covered by each soil type.

        :param aligned: (AlignedSoilMap) The farmlands layer and its matching soil types.
        :return: (dict) {farmland_number: {soil_type: percentage}}
        """
        return self._composition(aligned.farmlands, aligned.soil_types, self.SOIL_TYPE_KEYS)

    def _compute_zones(
        self, aligned: AlignedSoilMap, numbers: set[int], map_obj: Map
    ) -> dict[int, dict[str, list[Polygon]]] | None:
        """
        Trace the polygons covering each soil type within each farmland.

        Skipped when the map has no width, as the polygons couldn't be placed
        in the same space as the farmland coordinates.

        :param aligned: (AlignedSoilMap) The farmlands layer and its matching soil types.
        :param numbers: (set[int]) The farmland numbers to trace.
        :param map_obj: (Map) The map being processed.
        :return: (dict | None) {farmland_number: {soil_type: [polygon, ...]}}, None if skipped.
        """
        if not map_obj.information or not map_obj.information.width:
            logger.warning("[%s]: Skipping zones for map %d — no map width.", self.name, map_obj.id)
            return None

        coordinate_scale: float = map_obj.information.width / aligned.farmlands.shape[1]
        zones: dict[int, dict[str, list[Polygon]]] = {}

        for number, window in self._farmland_windows(aligned.farmlands, numbers).items():
            farmland_mask: np.ndarray = aligned.farmlands[window] == number
            offset: tuple[int, int] = (window[1].start, window[0].start)
            soil_zones: dict[str, list[Polygon]] = {}

            for value, soil_type in self.SOIL_TYPE_KEYS.items():
                mask: np.ndarray = farmland_mask & (aligned.soil_types[window] == value)
                polygons = self._trace_zones(mask, coordinate_scale, offset)
                if polygons:
                    soil_zones[soil_type] = polygons

            zones[number] = SoilZones(**soil_zones).model_dump()

        return zones

    def _trace_zones(
        self, mask: np.ndarray, coordinate_scale: float, offset: tuple[int, int]
    ) -> list[Polygon]:
        """
        Trace every patch of a mask large enough to keep into a polygon.

        :param mask: (np.ndarray) Boolean mask of one soil type within a farmland's window.
        :param coordinate_scale: (float) Meters per layer pixel.
        :param offset: (tuple[int, int]) The window's (x, y) origin in layer pixels.
        :return: (list[Polygon]) One polygon per patch, empty if none qualified.
        """
        if not mask.any():
            return []

        contours, _ = cv2.findContours(
            self._clean_mask(mask), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )

        return [
            self._contour_polygon(contour, coordinate_scale, offset)
            for contour in self._large_contours(contours)
        ]

    @classmethod
    def _farmland_windows(
        cls, farmlands_pixels: np.ndarray, numbers: set[int]
    ) -> dict[int, tuple[slice, slice]]:
        """
        Find each farmland's bounding box, padded so cleaning the mask behaves as it does on the full layer.

        :param farmlands_pixels: (np.ndarray) The farmlands layer pixels.
        :param numbers: (set[int]) The farmland numbers to find.
        :return: (dict) {farmland_number: (row slice, column slice)}
        """
        height, width = farmlands_pixels.shape
        margin: int = cls.OPENING_KERNEL_SIZE // 2 + 1

        order: np.ndarray = np.argsort(farmlands_pixels, axis=None, kind="stable")
        values, starts = np.unique(farmlands_pixels.ravel()[order], return_index=True)
        ends: np.ndarray = np.append(starts[1:], order.size)

        windows: dict[int, tuple[slice, slice]] = {}
        for value, start, end in zip(values, starts, ends, strict=True):
            if int(value) not in numbers:
                continue

            rows, columns = np.divmod(order[start:end], width)
            windows[int(value)] = (
                slice(max(int(rows.min()) - margin, 0), min(int(rows.max()) + margin + 1, height)),
                slice(
                    max(int(columns.min()) - margin, 0), min(int(columns.max()) + margin + 1, width)
                ),
            )

        return windows
