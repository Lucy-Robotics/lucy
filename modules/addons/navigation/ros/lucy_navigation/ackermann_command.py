# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import dataclass
import math

from lucy_teleop_gamepad.gamepad_mapping import DriveCommand
from lucy_teleop_gamepad.gamepad_mapping import STOP


@dataclass(frozen=True)
class AckermannLimits:
    wheelbase: float = 0.325
    max_steering: float = 0.34
    max_speed: float = 1.0
    # The motor does not start below about 0.2 m/s.
    min_speed: float = 0.2
    stop_below: float = 0.05


def _clamp(value: float, limit: float) -> float:
    return max(-limit, min(limit, value))


def command_from_twist(
    linear: float, angular: float, limits: AckermannLimits
) -> DriveCommand:
    if abs(linear) < limits.stop_below:
        return STOP
    steering = math.atan(limits.wheelbase * angular / linear)
    speed = min(max(abs(linear), limits.min_speed), limits.max_speed)
    return DriveCommand(
        speed=math.copysign(speed, linear),
        steering_angle=_clamp(steering, limits.max_steering),
    )
