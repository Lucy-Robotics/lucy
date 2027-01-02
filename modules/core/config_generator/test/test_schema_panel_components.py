# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Tests for the schema's ``panel_components:`` list."""

from __future__ import annotations

from pathlib import Path

from lucy_config_generator.schema import validate_hardware_yaml
import pytest
import yaml

_FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _mapping(components):
    with (_FIXTURES / "test_mapping.yaml").open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    data["panel_components"] = components
    return data


def test_schema_accepts_components_with_and_without_params():
    validate_hardware_yaml(
        _mapping([{"type": "joint_sliders"}, {"type": "wheel_drive", "params": {}}])
    )


@pytest.mark.parametrize(
    ("components", "message"),
    [
        ({"type": "wheel_drive"}, r"panel_components must be a list"),
        (["wheel_drive"], r"panel_components\[0\] must be a map"),
        ([{"params": {}}], r"panel_components\[0\]\.type"),
        ([{"type": " "}], r"panel_components\[0\]\.type"),
        (
            [{"type": "joint_sliders"}, {"type": "wheel_drive", "params": []}],
            r"panel_components\[1\]\.params must be a map",
        ),
    ],
)
def test_schema_rejects_malformed_components(components, message):
    with pytest.raises(ValueError, match=message):
        validate_hardware_yaml(_mapping(components))
