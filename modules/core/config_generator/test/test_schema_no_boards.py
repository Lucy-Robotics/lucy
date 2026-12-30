from __future__ import annotations

import copy
from pathlib import Path
import re

from lucy_config_generator.generate import generate_from_xacro_string_for_tests
from lucy_config_generator.generated_files import resolve_generated_files
from lucy_config_generator.schema import validate_hardware_yaml

import pytest
import yaml

_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "test_mapping.yaml"
_MAPPING = yaml.safe_load(_FIXTURE.read_text(encoding="utf-8"))


def _robot_without_lucy_boards() -> dict:
    data = copy.deepcopy(_MAPPING)
    data["boards"] = {}
    data["actuators"] = []
    data["sensors"] = []
    return data


def test_robot_without_lucy_boards_is_valid():
    validate_hardware_yaml(_robot_without_lucy_boards())


def test_boards_must_still_be_a_map():
    data = _robot_without_lucy_boards()
    data["boards"] = []
    with pytest.raises(ValueError, match="boards must be a map"):
        validate_hardware_yaml(data)


def test_actuator_on_a_missing_board_is_rejected():
    data = _robot_without_lucy_boards()
    data["actuators"] = copy.deepcopy(_MAPPING["actuators"][:1])
    with pytest.raises(ValueError):
        validate_hardware_yaml(data)


def test_a_robot_without_lucy_boards_is_only_emulated_in_mock_mode_and_gets_no_broadcaster():
    data = _robot_without_lucy_boards()
    out = generate_from_xacro_string_for_tests(
        data,
        '<robot name="r"><link name="base_link"/><link name="laser"/>'
        '<joint name="base_link_to_laser" type="fixed"><parent link="base_link"/>'
        '<child link="laser"/></joint></robot>',
        {"ros2_control", "controllers"},
    )
    names = resolve_generated_files(data)
    xacro = out[names["ros2_control_xacro"]]
    mock = re.search(r"<xacro:if\b.*?</xacro:if>", xacro, re.S)[0]
    real = re.search(r"<xacro:unless\b.*?</xacro:unless>", xacro, re.S)[0]
    assert "lucy_emulator_control/EmulatorSystem" in mock
    assert "mock_components/GenericSystem" in real
    assert "joint_state_broadcaster" not in out[names["controllers_yaml"]]
