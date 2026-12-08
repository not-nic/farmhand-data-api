"""
Module containing unit tests for the MapCropExtractionService, covering maps whose
fruitTypes file references crop XMLs outside the conventional '/foliage' directory.
"""

import logging
from pathlib import Path
from zipfile import ZipFile

from src.api.services.file_parser_service import ExtractedZip, FileParserService
from src.api.services.maps.map_crop_extraction_service import MapCropExtractionService

MOD_DESC = b'<modDesc><maps><map id="M" configFilename="maps/map.xml"/></maps></modDesc>'
MAP_XML = b'<map><fruitTypes filename="maps/config/fruitTypes.xml"/></map>'


def _build_zip(tmp_path: Path, files: dict[str, bytes], with_config: bool = True) -> str:
    """
    Write a mod layout to a real .zip on disk.

    :param tmp_path: Pytest tmp_path fixture, used as the zip's directory.
    :param files: Relative path (as it would sit in the mod's zip) -> content.
    :param with_config: Whether to add a modDesc.xml and map.xml pointing at
        maps/config/fruitTypes.xml.
    :return: Path to the written .zip archive.
    """
    if with_config:
        files = {"modDesc.xml": MOD_DESC, "maps/map.xml": MAP_XML, **files}

    archive = tmp_path / "mod.zip"
    with ZipFile(archive, "w") as zip_file:
        for name, content in files.items():
            zip_file.writestr(name, content)
    return str(archive)


def _fruit_types(*filenames: str) -> bytes:
    """
    :param filenames: fruitType filename attributes, as written in the map's fruitTypes file.
    :return: A fruitTypes document referencing them.
    """
    entries = "".join(f'<fruitType filename="{name}"/>' for name in filenames)
    return f"<map><fruitTypes>{entries}</fruitTypes></map>".encode()


def _extract(zip_path: str) -> ExtractedZip:
    """
    Run the generic file parser then crop extraction, as MapExtractionService does.

    :param zip_path: Path to the .zip archive.
    :return: The extracted zip, with crop XMLs merged into its files.
    """
    extracted = FileParserService().process(zip_path)
    crop_files = MapCropExtractionService().extract(zip_path, extracted.root_dir)
    extracted.files = list(dict.fromkeys([*extracted.files, *crop_files]))
    return extracted


def _crop_xml_paths(extracted: ExtractedZip) -> set[str]:
    """
    :param extracted: An ExtractedZip.
    :return: The relative POSIX paths of every file under extra/crops/.
    """
    return {
        f.relative_to(extracted.root_dir).as_posix()
        for f in extracted.files
        if f.relative_to(extracted.root_dir).parts[:2] == ("extra", "crops")
    }


def _crop(extracted: ExtractedZip, basename: str) -> bytes:
    """
    :param extracted: An ExtractedZip.
    :param basename: A file name under extra/crops/.
    :return: That file's bytes.
    """
    return (extracted.root_dir / "extra" / "crops" / basename).read_bytes()


class TestMapCropExtractionService:
    """
    Tests covering the 18 maps whose crop XMLs live outside '/foliage' and were
    previously dropped during extraction.
    """

    def test_foliage_directory_crops_still_work(self, tmp_path):
        """
        The conventional case (maps/foliage/<crop>/<crop>.xml) keeps working, with
        no textures extracted.
        """
        zip_path = _build_zip(
            tmp_path,
            {
                "maps/config/fruitTypes.xml": _fruit_types("maps/foliage/wheat/wheat.xml"),
                "maps/foliage/wheat/wheat.xml": b"<foliageType/>",
                "maps/foliage/wheat/wheat_diffuse.png": b"not-xml",
            },
        )

        assert _crop_xml_paths(_extract(zip_path)) == {"extra/crops/wheat.xml"}

    def test_crops_directory_layout(self, tmp_path):
        """
        313533 (Ladyhill), 317438, 338199, 355814: crop XMLs directly under 'crops/',
        meadow under 'xmlFiles/' or 'xml_files/'.
        """
        zip_path = _build_zip(
            tmp_path,
            {
                "maps/config/fruitTypes.xml": _fruit_types(
                    "$data/foliage/maize/maize.xml",
                    "crops/wheat.xml",
                    "crops/barley.xml",
                    "mapUS/xmlFiles/meadowUS/meadowUS.xml",
                    "xml_files/meadowUS/grass.xml",
                ),
                "crops/wheat.xml": b"<foliageType>wheat</foliageType>",
                "crops/barley.xml": b"<foliageType>barley</foliageType>",
                "mapUS/xmlFiles/meadowUS/meadowUS.xml": b"<foliageType>meadow</foliageType>",
                "xml_files/meadowUS/grass.xml": b"<foliageType>grass</foliageType>",
            },
        )

        extracted = _extract(zip_path)

        assert _crop_xml_paths(extracted) == {
            "extra/crops/wheat.xml",
            "extra/crops/barley.xml",
            "extra/crops/meadowUS.xml",
            "extra/crops/grass.xml",
        }
        assert _crop(extracted, "wheat.xml") == b"<foliageType>wheat</foliageType>"

    def test_peat_and_shared_directory_layouts(self, tmp_path):
        """
        314500, 320608, 336916: 'maps/peat/peat.xml'. 335742: 'shared/riceLongGrain.xml'
        alongside working 'maps/foliage/' crops.
        """
        zip_path = _build_zip(
            tmp_path,
            {
                "maps/config/fruitTypes.xml": _fruit_types(
                    "maps/peat/peat.xml",
                    "maps/foliage/wheat/wheat.xml",
                    "shared/riceLongGrain.xml",
                ),
                "maps/peat/peat.xml": b"<foliageType>peat</foliageType>",
                "maps/foliage/wheat/wheat.xml": b"<foliageType>wheat</foliageType>",
                "shared/riceLongGrain.xml": b"<foliageType>rice</foliageType>",
                "shared/unrelated.xml": b"<other/>",
            },
        )

        assert _crop_xml_paths(_extract(zip_path)) == {
            "extra/crops/peat.xml",
            "extra/crops/wheat.xml",
            "extra/crops/riceLongGrain.xml",
        }

    def test_castile_and_leon_cultivos_layout(self, tmp_path):
        """
        336009 (Castile and Leon): custom crops under 'CYLNH/Cultivos/<crop>/'.
        """
        zip_path = _build_zip(
            tmp_path,
            {
                "maps/config/fruitTypes.xml": _fruit_types(
                    "CYLNH/Cultivos/uva/vinedo.xml",
                    "CYLNH/Cultivos/aceituna/olivo.xml",
                ),
                "CYLNH/Cultivos/uva/vinedo.xml": b"<foliageType>vinedo</foliageType>",
                "CYLNH/Cultivos/aceituna/olivo.xml": b"<foliageType>olivo</foliageType>",
            },
        )

        assert _crop_xml_paths(_extract(zip_path)) == {
            "extra/crops/vinedo.xml",
            "extra/crops/olivo.xml",
        }

    def test_foliage_row_crop_layout_alongside_foliage(self, tmp_path):
        """
        354625, 357332, 358719, 362799, 364769, 366793, 370049, 370094, 375419:
        '.../foliageRowCrop/<crop>/' next to working '.../foliage/<crop>/' entries.
        """
        zip_path = _build_zip(
            tmp_path,
            {
                "maps/config/fruitTypes.xml": _fruit_types(
                    "mapAS/foliage/wheat/wheat.xml",
                    "mapAS/foliageRowCrop/canola/canola.xml",
                    "mapAS/foliageRowCrop/soybean/soybean.xml",
                ),
                "mapAS/foliage/wheat/wheat.xml": b"<foliageType>wheat</foliageType>",
                "mapAS/foliageRowCrop/canola/canola.xml": b"<foliageType>canola</foliageType>",
                "mapAS/foliageRowCrop/soybean/soybean.xml": b"<foliageType>soy</foliageType>",
            },
        )

        assert _crop_xml_paths(_extract(zip_path)) == {
            "extra/crops/wheat.xml",
            "extra/crops/canola.xml",
            "extra/crops/soybean.xml",
        }

    def test_archive_with_top_level_mod_directory(self, tmp_path):
        """
        Paths in fruitTypes are relative to the directory holding modDesc.xml, which
        may be nested inside the archive.
        """
        zip_path = _build_zip(
            tmp_path,
            {
                "FS25_Map/modDesc.xml": MOD_DESC,
                "FS25_Map/maps/map.xml": MAP_XML,
                "FS25_Map/maps/config/fruitTypes.xml": _fruit_types("crops/wheat.xml"),
                "FS25_Map/crops/wheat.xml": b"<foliageType>wheat</foliageType>",
            },
            with_config=False,
        )

        assert _crop_xml_paths(_extract(zip_path)) == {"extra/crops/wheat.xml"}

    def test_falls_back_to_any_fruit_types_file_without_mod_desc(self, tmp_path):
        """
        Without a resolvable modDesc.xml, any '*fruitTypes*.xml' in the archive is used.
        """
        zip_path = _build_zip(
            tmp_path,
            {
                "maps/maps_fruitTypes.xml": _fruit_types("crops/oat.xml"),
                "crops/oat.xml": b"<foliageType>oat</foliageType>",
            },
            with_config=False,
        )

        assert _crop_xml_paths(_extract(zip_path)) == {"extra/crops/oat.xml"}

    def test_base_game_fruit_types_list_extracts_nothing(self, tmp_path):
        """
        A map using the base game's fruitTypes ('$data/...') has no crops of its own.
        """
        zip_path = _build_zip(
            tmp_path,
            {
                "modDesc.xml": MOD_DESC,
                "maps/map.xml": b'<map><fruitTypes filename="$data/maps/maps_fruitTypes.xml"/></map>',
                "crops/wheat.xml": b"<foliageType/>",
            },
            with_config=False,
        )

        assert _crop_xml_paths(_extract(zip_path)) == set()

    def test_stored_under_the_basename_written_in_fruit_types(self, tmp_path):
        """
        Matching is case-insensitive with a basename fallback, but the file is stored
        under the name as written: CropsXmlHandler fetches that key, and S3 keys are
        case-sensitive.
        """
        zip_path = _build_zip(
            tmp_path,
            {
                "maps/config/fruitTypes.xml": _fruit_types(
                    "Crops/Wheat.XML",
                    "foliageRowCrop/maize/maize.xml",
                ),
                "crops/wheat.xml": b"<foliageType>wheat</foliageType>",
                # Nested one level deeper than the referenced path.
                "maps/foliageRowCrop/maize/maize.xml": b"<foliageType>maize</foliageType>",
            },
        )

        assert _crop_xml_paths(_extract(zip_path)) == {
            "extra/crops/Wheat.XML",
            "extra/crops/maize.xml",
        }

    def test_missing_referenced_crop_file_is_logged_and_skipped(self, tmp_path, caplog):
        """
        A referenced file absent from the archive is warned about, not raised.
        """
        zip_path = _build_zip(
            tmp_path,
            {
                "maps/config/fruitTypes.xml": _fruit_types("crops/wheat.xml", "crops/missing.xml"),
                "crops/wheat.xml": b"<foliageType/>",
            },
        )

        with caplog.at_level(logging.WARNING):
            extracted = _extract(zip_path)

        assert _crop_xml_paths(extracted) == {"extra/crops/wheat.xml"}
        assert "crops/missing.xml" in caplog.text

    def test_referenced_file_replaces_a_foliage_file_with_the_same_basename(self, tmp_path):
        """
        If the generic '/foliage' rule kept a different wheat.xml, the one fruitTypes
        references wins and appears once.
        """
        zip_path = _build_zip(
            tmp_path,
            {
                "maps/config/fruitTypes.xml": _fruit_types("crops/wheat.xml"),
                "crops/wheat.xml": b"<foliageType>referenced</foliageType>",
                "maps/foliage/wheat/wheat.xml": b"<foliageType>unused</foliageType>",
            },
        )

        extracted = _extract(zip_path)

        assert _crop_xml_paths(extracted) == {"extra/crops/wheat.xml"}
        assert len(extracted.files) == len(set(extracted.files))
        assert _crop(extracted, "wheat.xml") == b"<foliageType>referenced</foliageType>"

    def test_basename_collision_first_reference_wins(self, tmp_path, caplog):
        """
        Two referenced files with the same basename: the first in list order wins.
        """
        zip_path = _build_zip(
            tmp_path,
            {
                "maps/config/fruitTypes.xml": _fruit_types(
                    "crops/a/grass.xml",
                    "crops/b/grass.xml",
                ),
                "crops/a/grass.xml": b"<foliageType>first</foliageType>",
                "crops/b/grass.xml": b"<foliageType>second</foliageType>",
            },
        )

        with caplog.at_level(logging.WARNING):
            extracted = _extract(zip_path)

        assert _crop(extracted, "grass.xml") == b"<foliageType>first</foliageType>"
        assert "collision" in caplog.text.lower()

    def test_non_xml_references_are_not_extracted(self, tmp_path):
        """
        Only XMLs are extracted, even if fruitTypes references something else.
        """
        zip_path = _build_zip(
            tmp_path,
            {
                "maps/config/fruitTypes.xml": _fruit_types("crops/wheat.i3d"),
                "crops/wheat.i3d": b"not-xml",
            },
        )

        assert _crop_xml_paths(_extract(zip_path)) == set()

    def test_unreadable_archive_returns_no_files(self, tmp_path):
        """
        A corrupt archive yields no crop files rather than raising; FileParserService
        reports the extraction failure itself.
        """
        archive = tmp_path / "bad.zip"
        archive.write_bytes(b"not-a-zip")

        assert MapCropExtractionService().extract(str(archive), tmp_path) == []
