# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field
from math import isfinite
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from lucy_teleop_gamepad.controls import checked_controls
from lucy_teleop_gamepad.gamepad_mapping import speed_scale_valid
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
    speed_scale: float = 1.0


def _checked_action(action: dict) -> dict:
    missing = {"action", "input", "label", "hint"} - set(action)
    if missing:
        raise ValueError(f"{action} has no {sorted(missing)[0]}")
    if action["input"] not in INPUTS:
        raise ValueError(f"{action['action']} input must be button or axis")
    speed = action.get("degrees_per_s")
    follows_trigger = "released_at" in action
    if "joint" in action and not (
        follows_trigger or isinstance(speed, (int, float)) and isfinite(speed)
    ):
        raise ValueError(f"{action['action']} degrees_per_s must be a number")
    if action.get("released_at", "min") not in ("min", "max"):
        raise ValueError(f"{action['action']} released_at must be min or max")
    return action


def read_robot_controls(path: Path) -> RobotControls:
    if not path.is_file():
        return RobotControls()
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    speed_scale = data.get("speed_scale", 1.0)
    if not speed_scale_valid(speed_scale):
        raise ValueError("speed_scale must be between 0 and 1")
    drive = data.get("drive")
    if drive and "speed_scale" in drive:
        raise ValueError("speed_scale goes beside drive, not in it")
    actions = [_checked_action(action) for action in data["actions"]]
    defaults = checked_controls(data["defaults"], actions)
    generic = checked_controls(data.get("generic_defaults", data["defaults"]), actions)
    return RobotControls(
        actions=actions,
        defaults={"xbox": defaults, "playstation": defaults, "generic": generic},
        drive=drive,
        speed_scale=float(speed_scale),
    )


def robot_controls(robot: str) -> RobotControls:
    if not robot:
        return RobotControls()
    share = Path(get_package_share_directory(robot))
    return read_robot_controls(share / "config" / "gamepad.yaml")
