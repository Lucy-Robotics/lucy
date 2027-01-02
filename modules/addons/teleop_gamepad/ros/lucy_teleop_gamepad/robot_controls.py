# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field
from pathlib import Path

from lucy_calibration.ros.paths import resolve_robot_root
from lucy_teleop_gamepad.controls import checked_controls
import yaml

CONTROLLERS = ("xbox", "playstation", "generic")
INPUTS = ("button", "axis")


@dataclass(frozen=True)
class RobotControls:
    actions: list[dict] = field(default_factory=list)
    defaults: dict[str, dict] = field(
        default_factory=lambda: {controller: {} for controller in CONTROLLERS}
    )
    drive: dict[str, float] | None = None


def _checked_action(action: dict) -> dict:
    missing = {"action", "input", "label", "hint"} - set(action)
    if missing:
        raise ValueError(f"{action} has no {sorted(missing)[0]}")
    if action["input"] not in INPUTS:
        raise ValueError(f"{action['action']} input must be button or axis")
    return action


def read_robot_controls(path: Path) -> RobotControls:
    if not path.is_file():
        return RobotControls()
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    actions = [_checked_action(action) for action in data["actions"]]
    defaults = checked_controls(data["defaults"], actions)
    generic = checked_controls(data.get("generic_defaults", data["defaults"]), actions)
    return RobotControls(
        actions=actions,
        defaults={"xbox": defaults, "playstation": defaults, "generic": generic},
        drive=data.get("drive"),
    )


def robot_controls(robot: str) -> RobotControls:
    if not robot:
        return RobotControls()
    return read_robot_controls(resolve_robot_root(robot) / "config" / "gamepad.yaml")
