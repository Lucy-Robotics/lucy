# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Boards with buses export their analog inputs as a ros2_control sensor."""

from __future__ import annotations

import copy
from pathlib import Path
import re

from lucy_config_generator.generate import board_sensor_name
from lucy_config_generator.generate import generate_from_xacro_string_for_tests
from lucy_config_generator.schema import GENERATED_FILES_DEFAULTS

import pytest
import yaml

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_INTERFACES = [
    "input_0",
    "input_1",
    "input_2",
    "input_3",
    "input_4",
    "input_5",
    "voltage",
    "current",
    "temperature",
]


def _mapping() -> dict:
    with (_FIXTURES / "test_mapping.yaml").open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def _urdf_xml() -> str:
    return (_FIXTURES / "test_robot.urdf.xacro").read_text(encoding="utf-8")


def _with_buses(data: dict, board_id: str) -> dict:
    data = copy.deepcopy(data)
    board = data["boards"][board_id]
    board["buses"] = [
        {
            "id": "internal",
            "kind": "internal_pwm",
            "channels": board["internal_servo_slots"],
        }
    ]
    return data


def _generated(data: dict, key: str) -> str:
    targets = {"ros2_control", "controllers"}
    files = generate_from_xacro_string_for_tests(data, _urdf_xml(), targets, None)
    return files[GENERATED_FILES_DEFAULTS[key]]


def _first_board(data: dict) -> str:
    return next(iter(data["boards"]))


def _sensors(xacro: str) -> list[tuple[str, list[str]]]:
    return [
        (name, re.findall(r'<state_interface name="(\w+)"', body))
        for name, body in re.findall(
            r'<sensor name="([^"]+)">(.*?)</sensor>', xacro, re.S
        )
    ]


def test_a_board_with_buses_exports_one_sensor_with_every_input():
    data = _mapping()
    board = _first_board(data)
    xacro = _generated(_with_buses(data, board), "ros2_control_xacro")
    assert _sensors(xacro) == [(board_sensor_name(board), _INTERFACES)]


def test_the_sensor_sits_inside_its_boards_ros2_control_block():
    data = _mapping()
    board = _first_board(data)
    xacro = _generated(_with_buses(data, board), "ros2_control_xacro")
    block = re.search(r"<ros2_control .*?</ros2_control>", xacro, re.S).group(0)
    assert f'<sensor name="{board_sensor_name(board)}">' in block


def test_boards_without_buses_export_no_sensor():
    xacro = _generated(_mapping(), "ros2_control_xacro")
    assert "<sensor" not in xacro


def test_only_the_boards_with_buses_get_a_sensor():
    data = _mapping()
    boards = list(data["boards"])
    if len(boards) < 2:
        pytest.skip("fixture has a single board")
    xacro = _generated(_with_buses(data, boards[0]), "ros2_control_xacro")
    assert [name for name, _ in _sensors(xacro)] == [board_sensor_name(boards[0])]


def test_the_broadcaster_publishes_the_board_sensor():
    data = _mapping()
    board = _first_board(data)
    controllers = yaml.safe_load(
        _generated(_with_buses(data, board), "controllers_yaml")
    )
    extra = controllers["joint_state_broadcaster"]["ros__parameters"]["extra_joints"]
    assert board_sensor_name(board) in extra


def test_the_broadcaster_list_is_unchanged_without_buses():
    controllers = _generated(_mapping(), "controllers_yaml")
    assert "_sensors" not in controllers
