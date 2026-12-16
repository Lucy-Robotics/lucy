# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class DriveLimits:
    max_speed: float = 1.0
    max_steering: float = 0.34
    speed_axis: int = 1
    steering_axis: int = 3
    deadzone: float = 0.05
    deadman_button: int = 5
    speed_scale: float = 1.0


@dataclass(frozen=True)
class DriveCommand:
    speed: float
    steering_angle: float


STOP = DriveCommand(speed=0.0, steering_angle=0.0)


def _stick(axes: Sequence[float], index: int, deadzone: float) -> float:
    if index >= len(axes):
        return 0.0
    value = max(-1.0, min(1.0, float(axes[index])))
    return 0.0 if abs(value) < deadzone else value


def speed_scale_valid(value: float) -> bool:
    return 0.0 <= value <= 1.0


def command_from_axes(axes: Sequence[float], limits: DriveLimits) -> DriveCommand:
    scale = max(0.0, min(1.0, limits.speed_scale))
    return DriveCommand(
        speed=_stick(axes, limits.speed_axis, limits.deadzone)
        * limits.max_speed
        * scale,
        steering_angle=_stick(axes, limits.steering_axis, limits.deadzone)
        * limits.max_steering,
    )


def deadman_held(buttons: Sequence[int], limits: DriveLimits) -> bool:
    return limits.deadman_button < len(buttons) and bool(buttons[limits.deadman_button])
