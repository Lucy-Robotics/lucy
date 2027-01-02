# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from lucy_config_generator.errors import CalibrationError
from lucy_config_generator.physical_limits import has_physical_limits


def servo_window_to_joint_limits(
    limit_min: float,
    limit_max: float,
    offset: float,
    direction: float,
    scale: float,
) -> tuple[float, float]:
    """Map a servo-frame travel window to URDF joint lower/upper (sorted)."""
    denom = direction * scale
    if denom == 0:
        raise CalibrationError("direction*scale must be non-zero")
    a = (limit_min - offset) * denom
    b = (limit_max - offset) * denom
    lo, hi = (a, b) if a <= b else (b, a)
    return round(lo, 6), round(hi, 6)


def urdf_limits_from_config(config: dict) -> dict[str, tuple[float, float]]:
    """Joint-space limits every mapped actuator's travel window implies."""
    limits: dict[str, tuple[float, float]] = {}
    for actuator in config.get("actuators") or []:
        joint = str(actuator.get("urdf_joint") or "").strip()
        if joint and has_physical_limits(actuator):
            limits[joint] = servo_window_to_joint_limits(
                float(actuator["limit_min"]),
                float(actuator["limit_max"]),
                float(actuator["offset"]),
                float(actuator.get("direction", 1)),
                float(actuator.get("scale", 1)),
            )
    return limits
