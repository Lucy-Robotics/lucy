# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import copy
from pathlib import Path

from lucy_config_generator.schema import validate_hardware_yaml
import pytest
import yaml

_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "test_mapping.yaml"
_MAPPING = yaml.safe_load(_FIXTURE.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "controller_manager",
    [
        None,
        {},
        [],
        {"update_rate": None},
        {"update_rate": "fast"},
        {"update_rate": 0},
        {"update_rate": -100},
        {"update_rate": 99.5},
        {"update_rate": True},
    ],
    ids=str,
)
def test_a_controller_manager_without_a_usable_rate_is_refused(controller_manager):
    data = copy.deepcopy(_MAPPING)
    data["controller_manager"] = controller_manager
    with pytest.raises(ValueError, match="controller_manager.update_rate"):
        validate_hardware_yaml(data)
