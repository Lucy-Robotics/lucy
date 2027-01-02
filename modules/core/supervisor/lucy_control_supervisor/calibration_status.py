# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

from lucy_config_generator import uncalibrated
from lucy_control_supervisor.stack_config import _StackConfig


def uncalibrated_actuators(hardware_yaml: Path | None) -> list[str]:
    if hardware_yaml is None:
        return []
    return uncalibrated.uncalibrated_actuators(hardware_yaml)


def calibration_message(cfg: _StackConfig, missing: list[str]) -> str:
    head = (
        "calibration requise: no physical limits for "
        + ", ".join(missing)
        + "; ros2_control stays off until a calibrated preset is activated"
    )
    if cfg.bridge_when_uncalibrated:
        return head + " (bridge started, torque off, for the calibration wizard)"
    return head + " (enter the limits in the panel's editor)"
