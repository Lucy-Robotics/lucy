# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class AxisBinding:
    axis: int
    invert: bool = False
    deadzone: float = 0.05


@dataclass(frozen=True)
class Controls:
    """With `reverse` bound, throttle and reverse are triggers; else throttle is a stick."""

    deadman: int
    throttle: AxisBinding
    steering: AxisBinding
    reverse: AxisBinding | None = None
    boost: int | None = None
    speed_up: int | None = None
    speed_down: int | None = None
    stop: int | None = None
    navigation_toggle: int | None = None


def drive_controls(controls: dict) -> Controls:
    return Controls(
        **{
            action: AxisBinding(**bound) if isinstance(bound, dict) else bound
            for action, bound in controls.items()
        }
    )


@dataclass(frozen=True)
class DriveLimits:
    """speed_scale lowers max_speed and boost_speed; it only caps max_reverse."""

    max_speed: float = 4.0
    max_reverse: float = 0.8
    boost_speed: float = 4.0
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


def trigger(axes: Sequence[float], binding: AxisBinding) -> float:
    """0 released to 1 fully pressed: game_controller_node reads a trigger from 0 down to -1."""
    if binding.axis >= len(axes):
        return 0.0
    value = float(axes[binding.axis])
    pulled = value if binding.invert else -value
    return 0.0 if pulled < binding.deadzone else min(1.0, pulled)


def throttle_from_axes(axes: Sequence[float], controls: Controls) -> float:
    """-1 (backward) to 1 (forward)."""
    if controls.reverse is None:
        return _stick(axes, controls.throttle)
    return trigger(axes, controls.throttle) - trigger(axes, controls.reverse)


def speed_scale_valid(value: float) -> bool:
    return 0.0 <= value <= 1.0


def command_from_axes(
    axes: Sequence[float],
    controls: Controls,
    limits: DriveLimits,
    boosting: bool = False,
) -> DriveCommand:
    scale = max(0.0, min(1.0, limits.speed_scale))
    throttle = throttle_from_axes(axes, controls)
    forward = limits.max_speed * scale
    speed = throttle * (forward if throttle > 0 else min(limits.max_reverse, forward))
    return DriveCommand(
        speed=limits.boost_speed * scale if boosting else speed,
        steering_angle=_stick(axes, controls.steering) * limits.max_steering,
    )


def boost_from_axes(
    axes: Sequence[float], controls: Controls, boost_held: bool, boosting: bool
) -> bool:
    """Full speed from the first press, kept until the throttle is let go or reverse is pulled."""
    if not (boost_held or boosting):
        return False
    if controls.reverse is not None and trigger(axes, controls.reverse):
        return False
    return throttle_from_axes(axes, controls) > 0
