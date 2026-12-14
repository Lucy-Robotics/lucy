from __future__ import annotations

import copy
from pathlib import Path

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
