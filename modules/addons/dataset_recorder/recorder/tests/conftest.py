# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import json
import math

import pytest
import yaml

# The calibrated range of a real SO-101, in ticks.
RANGES = {
    "shoulder_pan": (782, 3422),
    "shoulder_lift": (866, 3268),
    "elbow_flex": (804, 3043),
    "wrist_flex": (879, 3231),
    "wrist_roll": (0, 4095),
    "gripper": (1982, 3482),
}
JOINTS = ("Rotation", "Pitch", "Elbow", "Wrist_Pitch", "Wrist_Roll", "Jaw")


@pytest.fixture
def config_dir(tmp_path, monkeypatch):
    """Lucy's store with one calibrated arm activated, as the panel leaves it."""
    monkeypatch.setenv("LUCY_CONFIG_DIR", str(tmp_path))
    actuators = [
        {"urdf_joint": joint, "offset": math.pi, "direction": 1, "scale": 1}
        for joint in JOINTS
    ]
    active = {"actuators": actuators, "meta": {"name": "my_arm"}}
    (tmp_path / "active.yaml").write_text(yaml.safe_dump(active, sort_keys=False))
    (tmp_path / "configs").mkdir()
    ranges = {
        motor: {"id": i, "drive_mode": 0, "range_min": low, "range_max": high}
        for i, (motor, (low, high)) in enumerate(RANGES.items(), start=1)
    }
    preset = tmp_path / "configs" / "my_arm.lerobot.json"
    preset.write_text(json.dumps(ranges))
    return tmp_path
