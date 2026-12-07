"""
Module containing unit tests for storing a map's i3d info layers.
"""

import pytest

from src.api.core.repositories.info_layer_repository import InfoLayerRepository
from src.api.core.repositories.map_information_repository import MapInformationRepository
from src.api.core.schema.mods.i3d import I3dModel, InfoLayerModel
from src.api.handlers.xml.i3d.info_layer_handler import InfoLayerHandler

PARSED = I3dModel(
    info_layers=[
        InfoLayerModel(layer_key="farmlands", grle_filename="infoLayer_farmlands.grle"),
        InfoLayerModel(layer_key="soilMap", grle_filename="infoLayer_soilMap.grle"),
    ]
)


class TestInfoLayerHandler:
    """
    Tests for InfoLayerHandler._store.
    """

    @pytest.mark.parametrize(
        ("soil_map_path", "expected"),
        [
            (None, {"farmlands", "soilMap"}),
            ("$data/maps/mapEU/data/soilMap.grle", {"farmlands"}),
        ],
    )
    def test_maps_xml_soil_map_takes_precedence(
        self, db, make_map, mocker, soil_map_path, expected
    ):
        map_obj = make_map()
        MapInformationRepository(db).upsert(map_id=map_obj.id, soil_map_path=soil_map_path)
        db.refresh(map_obj)

        InfoLayerHandler(db, mocker.MagicMock())._store(map_obj, PARSED)

        layers = InfoLayerRepository(db).get_by_map_id(map_obj.id)
        assert {layer.layer_key for layer in layers} == expected

    def test_base_game_i3d_soil_map_is_registered(self, db, make_map, mocker):
        map_obj = make_map()
        MapInformationRepository(db).upsert(map_id=map_obj.id, soil_map_path=None)
        db.refresh(map_obj)
        handler = InfoLayerHandler(db, mocker.MagicMock())
        register = mocker.patch.object(handler.soil_map_service, "register")
        path = "$data/maps/mapEU/data/infoLayer_soilMaps.png"
        parsed = I3dModel(
            info_layers=[
                InfoLayerModel(
                    layer_key="soilMap", grle_filename="infoLayer_soilMaps.grle", path=path
                ),
            ]
        )

        handler._store(map_obj, parsed)

        register.assert_called_once_with(map_obj, path)
        assert InfoLayerRepository(db).get_by_map_id(map_obj.id) == []
