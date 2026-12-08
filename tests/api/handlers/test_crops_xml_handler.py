"""
Module containing unit tests for resolving a map's crops.
"""

from botocore.exceptions import ClientError

from src.api.constants import MapCropOrigin
from src.api.core.db.models import Crop
from src.api.handlers.xml.crops_xml_handler import CropsXmlHandler
from tests.crop_xml import BARLEY

RYE_FOLIAGE = b"""<foliageType>
<fruitType name="rye" shownOnMap="true">
    <harvest litersPerSqm="0.85"/>
    <seeding litersPerSqm="0.018" isAvailable="true"/>
</fruitType>
</foliageType>"""

WHEAT_FOLIAGE = b"""<foliageType>
<fruitType name="wheat" shownOnMap="true">
    <harvest litersPerSqm="1.5"/>
    <seeding litersPerSqm="0.02" isAvailable="true"/>
</fruitType>
</foliageType>"""

MEADOW_FOLIAGE = b"""<foliageType>
<fruitType name="meadow" shownOnMap="false"/>
</foliageType>"""


def _missing() -> ClientError:
    return ClientError({"Error": {"Code": "NoSuchKey", "Message": "missing"}}, "GetObject")


def _aws(mocker, responses: dict[str, bytes]):
    """
    :param responses: URI -> content. A URI mapped to None raises a missing-key ClientError.
    """

    def get_content_from_uri(uri: str) -> bytes:
        if uri not in responses:
            raise AssertionError(f"unexpected fetch: {uri}")
        if responses[uri] is None:
            raise _missing()
        return responses[uri]

    aws = mocker.MagicMock()
    aws.get_content_from_uri.side_effect = get_content_from_uri
    return aws


def _barley_crop(**fields) -> Crop:
    return Crop(
        **{
            "fruit_type": "BARLEY",
            "name": "Barley",
            "config_path": "foliage/barley/barley.xml",
            "yield_liters_per_sqm": 0.96,
            "seed_liters_per_sqm": 0.0265,
            "default_crop": True,
            "price_per_liter": 0.313,
            **fields,
        }
    )


class TestCropsXmlHandlerResolve:
    """
    Tests for CropsXmlHandler._resolve.
    """

    def test_default_crop_list_is_used_when_the_map_has_no_fruit_types_file(self, db, make_map):
        db.add(_barley_crop())
        db.add(
            Crop(
                fruit_type="MAIZE",
                name="Corn",
                config_path="foliage/maize/maize.xml",
                yield_liters_per_sqm=0.92,
                default_crop=False,
            )
        )
        db.commit()
        map_obj = make_map(data_uri="s3://bucket/map")
        handler = CropsXmlHandler(db, None)

        resolved = {c.fruit_type: c for c in handler._resolve(map_obj, b"<map></map>")}

        assert list(resolved) == ["BARLEY", "MAIZE"]
        assert {c.origin for c in resolved.values()} == {MapCropOrigin.BASE}

    def test_map_authored_foliage_matching_the_catalogue_is_an_override(self, db, make_map, mocker):
        db.add(_barley_crop())
        db.commit()
        map_obj = make_map(data_uri="s3://bucket/map")
        aws = _aws(
            mocker,
            {
                "s3://bucket/map/config/fruitTypes.xml": (
                    b'<map><fruitTypes><fruitType filename="maps/foliage/barley/barley.xml"/>'
                    b"</fruitTypes></map>"
                ),
                "s3://bucket/map/extra/crops/barley.xml": BARLEY,
            },
        )
        handler = CropsXmlHandler(db, aws)
        map_xml = b'<map><fruitTypes filename="maps/config/fruitTypes.xml"/></map>'

        [entry] = handler._resolve(map_obj, map_xml)

        assert entry.origin == MapCropOrigin.OVERRIDE
        assert entry.fruit_type == "BARLEY"
        assert entry.name == "Barley"

    def test_catalogue_crops_the_map_does_not_list_are_added(self, db, make_map, mocker):
        db.add(_barley_crop())
        db.add(
            Crop(
                fruit_type="ONION",
                name="Onions",
                config_path="foliage/onion/onion.xml",
                yield_liters_per_sqm=3.5,
                default_crop=False,
                price_per_liter=0.2,
            )
        )
        db.commit()
        map_obj = make_map(data_uri="s3://bucket/map")
        aws = _aws(
            mocker,
            {
                "s3://bucket/map/config/fruitTypes.xml": (
                    b'<map><fruitTypes><fruitType filename="maps/foliage/rye/rye.xml"/>'
                    b"</fruitTypes></map>"
                ),
                "s3://bucket/map/extra/crops/rye.xml": RYE_FOLIAGE,
                "s3://bucket/map/config/fillTypes.xml": (
                    b'<map><fillTypes><fillType name="ONION">'
                    b'<economy pricePerLiter="0.9"/></fillType></fillTypes></map>'
                ),
            },
        )
        handler = CropsXmlHandler(db, aws)
        map_xml = b"""<map>
<fruitTypes filename="maps/config/fruitTypes.xml"/>
<fillTypes filename="maps/config/fillTypes.xml"/>
</map>"""

        resolved = {c.fruit_type: c for c in handler._resolve(map_obj, map_xml)}

        assert set(resolved) == {"RYE", "ONION", "BARLEY"}
        assert resolved["BARLEY"].origin == MapCropOrigin.BASE
        assert resolved["BARLEY"].config_path == "$data/foliage/barley/barley.xml"
        assert resolved["ONION"].origin == MapCropOrigin.BASE
        assert resolved["ONION"].config_path == "$data/foliage/onion/onion.xml"
        assert resolved["ONION"].price_per_liter == 0.9

    def test_custom_only_fruit_types_keep_base_crops_unless_redefined(self, db, make_map, mocker):
        """
        Some maps (e.g. 312208) list only their custom crops; base crops are still
        available, but one the map redefines comes from the map's own foliage.
        """
        db.add(_barley_crop())
        db.add(
            Crop(
                fruit_type="WHEAT",
                name="Wheat",
                config_path="foliage/wheat/wheat.xml",
                yield_liters_per_sqm=0.9,
                default_crop=True,
            )
        )
        db.commit()
        map_obj = make_map(data_uri="s3://bucket/map")
        aws = _aws(
            mocker,
            {
                "s3://bucket/map/config/fruitTypes.xml": (
                    b"<map><fruitTypes>"
                    b'<fruitType filename="maps/foliage/rye/rye.xml"/>'
                    b'<fruitType filename="maps/foliage/wheat/wheat.xml"/>'
                    b"</fruitTypes></map>"
                ),
                "s3://bucket/map/extra/crops/rye.xml": RYE_FOLIAGE,
                "s3://bucket/map/extra/crops/wheat.xml": WHEAT_FOLIAGE,
            },
        )
        handler = CropsXmlHandler(db, aws)
        map_xml = b'<map><fruitTypes filename="maps/config/fruitTypes.xml"/></map>'

        resolved = handler._resolve(map_obj, map_xml)
        by_fruit_type = {c.fruit_type: c for c in resolved}

        assert len(resolved) == 3
        assert by_fruit_type["RYE"].origin == MapCropOrigin.CUSTOM
        assert by_fruit_type["WHEAT"].origin == MapCropOrigin.OVERRIDE
        assert by_fruit_type["WHEAT"].config_path == "maps/foliage/wheat/wheat.xml"
        assert by_fruit_type["WHEAT"].yield_liters_per_sqm == 1.5
        assert by_fruit_type["BARLEY"].origin == MapCropOrigin.BASE

    def test_a_non_default_crop_the_map_lists_is_not_duplicated(self, db, make_map, mocker):
        db.add(_barley_crop(default_crop=False))
        db.commit()
        map_obj = make_map(data_uri="s3://bucket/map")
        aws = _aws(
            mocker,
            {
                "s3://bucket/map/config/fruitTypes.xml": (
                    b'<map><fruitTypes><fruitType filename="$data/foliage/barley/barley.xml"/>'
                    b"</fruitTypes></map>"
                ),
            },
        )
        handler = CropsXmlHandler(db, aws)
        map_xml = b'<map><fruitTypes filename="maps/config/fruitTypes.xml"/></map>'

        resolved = handler._resolve(map_obj, map_xml)

        assert [c.fruit_type for c in resolved] == ["BARLEY"]

    def test_map_authored_foliage_absent_from_the_catalogue_is_custom(self, db, make_map, mocker):
        map_obj = make_map(data_uri="s3://bucket/map")
        aws = _aws(
            mocker,
            {
                "s3://bucket/map/config/fruitTypes.xml": (
                    b'<map><fruitTypes><fruitType filename="maps/foliage/rye/rye.xml"/>'
                    b"</fruitTypes></map>"
                ),
                "s3://bucket/map/extra/crops/rye.xml": RYE_FOLIAGE,
            },
        )
        handler = CropsXmlHandler(db, aws)
        map_xml = b'<map><fruitTypes filename="maps/config/fruitTypes.xml"/></map>'

        [entry] = handler._resolve(map_obj, map_xml)

        assert entry.origin == MapCropOrigin.CUSTOM
        assert entry.fruit_type == "RYE"
        assert entry.name == "Rye"

    def test_hidden_foliage_is_skipped(self, db, make_map, mocker):
        map_obj = make_map(data_uri="s3://bucket/map")
        aws = _aws(
            mocker,
            {
                "s3://bucket/map/config/fruitTypes.xml": (
                    b'<map><fruitTypes><fruitType filename="maps/foliage/meadow/meadow.xml"/>'
                    b"</fruitTypes></map>"
                ),
                "s3://bucket/map/extra/crops/meadow.xml": MEADOW_FOLIAGE,
            },
        )
        handler = CropsXmlHandler(db, aws)
        map_xml = b'<map><fruitTypes filename="maps/config/fruitTypes.xml"/></map>'

        assert handler._resolve(map_obj, map_xml) == []

    def test_map_price_and_precision_farming_override_the_catalogue(self, db, make_map, mocker):
        db.add(
            _barley_crop(
                nitrogen_targets={"loam": 180.0},
                yield_potential={"loam": 1.25},
                nitrogen_per_kg_ha=180.0,
            )
        )
        db.commit()
        map_obj = make_map(data_uri="s3://bucket/map")
        aws = _aws(
            mocker,
            {
                "s3://bucket/map/config/fillTypes.xml": (
                    b'<map><fillTypes><fillType name="BARLEY">'
                    b'<economy pricePerLiter="0.5"/></fillType></fillTypes></map>'
                ),
            },
        )
        handler = CropsXmlHandler(db, aws)
        map_xml = b"""<map>
<fillTypes filename="maps/config/fillTypes.xml"/>
<precisionFarming><fruitRequirements>
<fruitRequirement fruitTypeName="BARLEY">
    <soil soilTypeIndex="1" targetLevel="10" reduction="10" yieldPotential="0.5"/>
    <soil soilTypeIndex="2" targetLevel="20" reduction="20" yieldPotential="0.6"/>
    <soil soilTypeIndex="3" targetLevel="999" reduction="30" yieldPotential="0.7"/>
    <soil soilTypeIndex="4" targetLevel="40" reduction="40" yieldPotential="0.8"/>
</fruitRequirement>
</fruitRequirements></precisionFarming>
</map>"""

        [entry] = handler._resolve(map_obj, map_xml)

        assert entry.price_per_liter == 0.5
        assert entry.nitrogen_per_kg_ha == 999.0

    def test_map_seed_rate_map_overrides_the_catalogue(self, db, make_map, mocker):
        db.add(
            _barley_crop(
                seed_rates={"low": {"seeds_per_sqm": 160.0, "liters_per_sqm": 0.0192}},
            )
        )
        db.commit()
        map_obj = make_map(data_uri="s3://bucket/map")
        aws = _aws(mocker, {})
        handler = CropsXmlHandler(db, aws)
        map_xml = b"""<map>
<precisionFarming><seedRateMap><fruitTypes>
<fruitType name="BARLEY">
    <seedRates rates="200 260 320" usages="0.02 0.03 0.04"/>
</fruitType>
</fruitTypes></seedRateMap></precisionFarming>
</map>"""

        [entry] = handler._resolve(map_obj, map_xml)

        assert entry.seed_rates["low"]["seeds_per_sqm"] == 200.0
        assert entry.seed_rates["medium"]["seeds_per_sqm"] == 260.0

    def test_missing_fruit_types_file_falls_back_to_the_default_list(self, db, make_map, mocker):
        db.add(_barley_crop())
        db.commit()
        map_obj = make_map(data_uri="s3://bucket/map")
        aws = _aws(mocker, {"s3://bucket/map/config/fruitTypes.xml": None})
        handler = CropsXmlHandler(db, aws)
        map_xml = b'<map><fruitTypes filename="maps/config/fruitTypes.xml"/></map>'

        [entry] = handler._resolve(map_obj, map_xml)

        assert entry.origin == MapCropOrigin.BASE
        assert entry.fruit_type == "BARLEY"

    def test_duplicate_fruit_type_keeps_the_first_entry(self, db, make_map, mocker):
        """
        A fruitTypes list can list two files resolving to the same fruit_type
        (e.g. a $data entry and a map-authored alias); only the first is kept.
        """
        db.add(_barley_crop())
        db.commit()
        map_obj = make_map(data_uri="s3://bucket/map")
        aws = _aws(
            mocker,
            {
                "s3://bucket/map/config/fruitTypes.xml": (
                    b"<map><fruitTypes>"
                    b'<fruitType filename="$data/foliage/barley/barley.xml"/>'
                    b'<fruitType filename="maps/foliage/winterBarley/winterBarley.xml"/>'
                    b"</fruitTypes></map>"
                ),
                "s3://bucket/map/extra/crops/winterBarley.xml": BARLEY,
            },
        )
        handler = CropsXmlHandler(db, aws)
        map_xml = b'<map><fruitTypes filename="maps/config/fruitTypes.xml"/></map>'

        [entry] = handler._resolve(map_obj, map_xml)

        assert entry.origin == MapCropOrigin.BASE
        assert entry.config_path == "$data/foliage/barley/barley.xml"

    def test_missing_foliage_file_is_skipped_not_raised(self, db, make_map, mocker):
        db.add(_barley_crop())
        db.commit()
        map_obj = make_map(data_uri="s3://bucket/map")
        aws = _aws(
            mocker,
            {
                "s3://bucket/map/config/fruitTypes.xml": (
                    b"<map><fruitTypes>"
                    b'<fruitType filename="maps/foliage/barley/barley.xml"/>'
                    b'<fruitType filename="maps/foliage/wheat/wheat.xml"/>'
                    b"</fruitTypes></map>"
                ),
                "s3://bucket/map/extra/crops/barley.xml": BARLEY,
                "s3://bucket/map/extra/crops/wheat.xml": None,
            },
        )
        handler = CropsXmlHandler(db, aws)
        map_xml = b'<map><fruitTypes filename="maps/config/fruitTypes.xml"/></map>'

        resolved = handler._resolve(map_obj, map_xml)

        assert {c.fruit_type for c in resolved} == {"BARLEY"}
