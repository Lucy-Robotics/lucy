# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import math


def steering_from_servo(
    servo: float, gain: float, offset: float, limit: float
) -> float:
    return max(-limit, min(limit, (servo - offset) / gain))


def roll_wheel(angle: float, speed: float, dt: float, radius: float) -> float:
    return math.remainder(angle + speed * dt / radius, math.tau)
