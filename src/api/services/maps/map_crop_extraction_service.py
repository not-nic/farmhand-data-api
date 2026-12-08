"""
A Python module containing a service to extract a Farming Simulator map's own crop
XMLs from its mod archive, wherever the mod author stored them.
"""

from pathlib import Path, PurePosixPath
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from src.api.constants import BaseGamePathPrefix
from src.api.core.logger import logger
from src.api.parsers.xml.crops.fruit_types_parser import FruitTypesXmlParser
from src.api.parsers.xml.maps_xml_parser import MapsXmlParser
from src.api.parsers.xml.mod_desc_xml_parser import ModDescXmlParser

CROPS_DIRECTORY = PurePosixPath("extra", "crops")
MOD_DESC_FILENAME = "moddesc.xml"


class MapCropExtractionService:
    """
    Extracts the crop XMLs referenced by a map's fruitTypes file into the
    restructured 'extra/crops/' directory.
    """

    def extract(self, archive_path: str, root_dir: Path) -> list[Path]:
        """
        Write every map-authored (non-'$data') crop XML that the map's fruitTypes
        file references to root_dir/extra/crops/<basename>.

        Files are stored under their basename as written in fruitTypes, because that
        is the key CropsXmlHandler fetches and S3 keys are case-sensitive. Each
        written file replaces any copy the generic '/foliage' rule put at the same
        path. If two references share a basename, the first in list order wins.

        :param archive_path: Path to the map's .zip archive.
        :param root_dir: Root of the restructured, extracted map.
        :return: The crop XMLs written, or an empty list if none could be resolved.
        """
        try:
            with ZipFile(archive_path) as archive:
                return self._extract_from_archive(archive, root_dir)
        except (BadZipFile, FileNotFoundError, PermissionError) as exc:
            logger.warning("[Crop-Extraction]: Could not read archive '%s': %s", archive_path, exc)
            return []

    def _extract_from_archive(self, archive: ZipFile, root_dir: Path) -> list[Path]:
        """
        :param archive: The open map archive.
        :param root_dir: Root of the restructured, extracted map.
        :return: The crop XMLs written.
        """
        names = [name for name in archive.namelist() if not name.endswith("/")]
        by_lower_name = {name.lower(): name for name in names}
        mod_root = self._mod_root(names)

        fruit_types_name = self._fruit_types_name(archive, mod_root, by_lower_name)
        if fruit_types_name is None:
            logger.debug("[Crop-Extraction]: No map-authored fruitTypes file found.")
            return []

        try:
            filenames = FruitTypesXmlParser().parse(archive.read(fruit_types_name))
        except ParseError:
            return []

        written: list[Path] = []
        claimed: dict[str, str] = {}
        for filename in filenames:
            if filename.startswith(BaseGamePathPrefix.DATA_DIR):
                continue

            source = self._locate(filename, mod_root, names, by_lower_name)
            if source is None:
                logger.warning(
                    "[Crop-Extraction]: Crop file '%s' referenced by '%s' was not found "
                    "in the archive.",
                    filename,
                    fruit_types_name,
                )
                continue

            basename = PurePosixPath(filename.replace("\\", "/")).name
            existing = claimed.get(basename.lower())
            if existing is not None:
                if existing != source:
                    logger.warning(
                        "[Crop-Extraction]: Basename collision for '%s' — keeping '%s', "
                        "ignoring '%s'.",
                        basename,
                        existing,
                        source,
                    )
                continue

            claimed[basename.lower()] = source
            target = root_dir / CROPS_DIRECTORY / basename
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(source))
            written.append(target)

        return written

    def _fruit_types_name(
        self, archive: ZipFile, mod_root: str, by_lower_name: dict[str, str]
    ) -> str | None:
        """
        Find the map's own fruitTypes file: modDesc.xml -> map config XML ->
        <fruitTypes filename>. Falls back to any '*fruitTypes*.xml' in the archive.

        :param archive: The open map archive.
        :param mod_root: The archive directory holding modDesc.xml, e.g. "" or "FS25_Map/".
        :param by_lower_name: Lower-cased archive name -> archive name.
        :return: The fruitTypes file's archive name, or None if the map uses the base game's.
        """
        fruit_types_path = self._configured_fruit_types_path(archive, mod_root, by_lower_name)
        if fruit_types_path is not None:
            if fruit_types_path.startswith(BaseGamePathPrefix.DATA_DIR):
                return None
            located = by_lower_name.get(f"{mod_root}{fruit_types_path}".lower())
            if located is not None:
                return located

        fallbacks = sorted(
            name
            for name in by_lower_name.values()
            if name.lower().endswith(".xml") and "fruittypes" in PurePosixPath(name).name.lower()
        )
        return fallbacks[0] if fallbacks else None

    @staticmethod
    def _configured_fruit_types_path(
        archive: ZipFile, mod_root: str, by_lower_name: dict[str, str]
    ) -> str | None:
        """
        :param archive: The open map archive.
        :param mod_root: The archive directory holding modDesc.xml.
        :param by_lower_name: Lower-cased archive name -> archive name.
        :return: The map XML's <fruitTypes filename>, as written, or None if unresolvable.
        """
        mod_desc_name = by_lower_name.get(f"{mod_root}{MOD_DESC_FILENAME}")
        if mod_desc_name is None:
            return None

        try:
            map_config = ModDescXmlParser().parse(archive.read(mod_desc_name)).map_config
            if map_config is None or not map_config.config_filename:
                return None

            map_xml_name = by_lower_name.get(f"{mod_root}{map_config.config_filename}".lower())
            if map_xml_name is None:
                return None

            return MapsXmlParser().parse(archive.read(map_xml_name)).fruit_types_path
        except ParseError, ValueError:
            return None

    @staticmethod
    def _mod_root(names: list[str]) -> str:
        """
        :param names: Every file name in the archive.
        :return: The directory holding the shallowest modDesc.xml, with a trailing
            slash, or "" if it sits at the archive root (or is missing).
        """
        mod_descs = [
            name for name in names if PurePosixPath(name).name.lower() == MOD_DESC_FILENAME
        ]
        if not mod_descs:
            return ""

        shallowest = min(mod_descs, key=lambda name: name.count("/"))
        parent = PurePosixPath(shallowest).parent.as_posix()
        return "" if parent == "." else f"{parent}/"

    @staticmethod
    def _locate(
        filename: str, mod_root: str, names: list[str], by_lower_name: dict[str, str]
    ) -> str | None:
        """
        Resolve a fruitTypes filename (relative to the mod root) to an archive XML,
        matching case-insensitively and falling back to a basename search.

        :param filename: The path as written in fruitTypes, e.g. "crops/wheat.xml".
        :param mod_root: The archive directory holding modDesc.xml.
        :param names: Every file name in the archive.
        :param by_lower_name: Lower-cased archive name -> archive name.
        :return: The matching archive name, or None if no XML matches.
        """
        normalised = PurePosixPath(filename.replace("\\", "/")).as_posix()
        direct = by_lower_name.get(f"{mod_root}{normalised}".lower())
        if direct is not None:
            return direct if direct.lower().endswith(".xml") else None

        basename = PurePosixPath(normalised).name.lower()
        if not basename.endswith(".xml"):
            return None

        candidates = sorted(name for name in names if PurePosixPath(name).name.lower() == basename)
        return candidates[0] if candidates else None
