# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path

from lucy_teleop_gamepad.gamepad_mapping import drive_controls
from lucy_teleop_gamepad.robot_controls import read_robot_controls

ROBOTS = Path(__file__).resolve().parents[4] / "robots"
CAR = read_robot_controls(ROBOTS / "robocar_urdf" / "config" / "gamepad.yaml")
GENERIC_DEFAULTS = drive_controls(CAR.defaults["generic"])
GAMEPAD_DEFAULTS = drive_controls(CAR.defaults["xbox"])
