# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from lucy_config_generator.actuators import actuator_spec
from lucy_config_generator.schema import derive_ros2_node_name
import yaml

SERVO_KEYS = (
    "stall_torque_nm",
    "stall_current_a",
    "no_load_current_a",
    "current_lsb_a",
)


def servo_args(hardware_yaml: Path, node_name: str) -> list[str]:
    if not hardware_yaml.is_file():
        return []
    config = yaml.safe_load(hardware_yaml.read_text(encoding="utf-8")) or {}
    return [
        _servo_arg(actuator["physical_pin"], actuator["model"])
        for actuator in config.get("actuators") or []
        if actuator.get("model")
        and derive_ros2_node_name(actuator["board"]) == node_name
    ]


def _servo_arg(servo_id: int, model: str) -> str:
    spec = actuator_spec(model)
    if missing := [key for key in SERVO_KEYS if key not in spec]:
        raise LookupError(f"{model}: its driver gives no {', '.join(missing)}")
    return ",".join(
        [f"servo={servo_id}", *(f"{key}={spec[key]}" for key in SERVO_KEYS)]
    )
