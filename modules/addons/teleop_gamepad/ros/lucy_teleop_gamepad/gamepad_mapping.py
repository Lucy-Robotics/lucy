# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from lucy_teleop_gamepad.controls import AxisBinding
from lucy_teleop_gamepad.controls import Controls


@dataclass(frozen=True)
class DriveLimits:
    max_speed: float = 1.0
    max_steering: float = 0.34
    speed_scale: float = 1.0


@dataclass(frozen=True)
class DriveCommand:
    speed: float
    steering_angle: float


STOP = DriveCommand(speed=0.0, steering_angle=0.0)


def _stick(axes: Sequence[float], binding: AxisBinding) -> float:
    if binding.axis >= len(axes):
        return 0.0
    value = max(-1.0, min(1.0, float(axes[binding.axis])))
    if abs(value) < binding.deadzone:
        return 0.0
    return -value if binding.invert else value


def speed_scale_valid(value: float) -> bool:
    return 0.0 <= value <= 1.0


def command_from_axes(
    axes: Sequence[float], controls: Controls, limits: DriveLimits
) -> DriveCommand:
    scale = max(0.0, min(1.0, limits.speed_scale))
    return DriveCommand(
        speed=_stick(axes, controls.throttle) * limits.max_speed * scale,
        steering_angle=_stick(axes, controls.steering) * limits.max_steering,
    )
