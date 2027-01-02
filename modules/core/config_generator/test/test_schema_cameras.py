# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from lucy_config_generator.schema import validate_hardware_yaml
import pytest
import yaml

_FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _mapping(cameras):
    data = yaml.safe_load((_FIXTURES / "test_mapping.yaml").read_text(encoding="utf-8"))
    data["cameras"] = cameras
    return data


@pytest.mark.parametrize(
    "cameras",
    [
        [],
        [{"usb_camera": None, "name": "USB", "compressed_topic": "/usb/jpeg"}],
    ],
)
def test_schema_accepts_cameras_the_panel_can_show(cameras):
    validate_hardware_yaml(_mapping(cameras))


@pytest.mark.parametrize(
    ("cameras", "message"),
    [
        (None, r"cameras must be a list"),
        ({"name": "head"}, r"cameras must be a list"),
        (["head"], r"cameras\[0\] must be a map"),
        ([{"name": "head"}, {"topic": "/image"}], r"cameras\[1\]\.name"),
        ([{"name": None}], r"cameras\[0\]\.name"),
    ],
)
def test_schema_rejects_cameras_gazebo_cannot_render(cameras, message):
    with pytest.raises(ValueError, match=message):
        validate_hardware_yaml(_mapping(cameras))
