# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

# One controller cycle: the follower gets each pose as it was read, with nothing in between.
FOLLOW_STEP_MS = 10
GENTLE_UNTIL_MS = 3000
FULL_SPEED_MS = 5000
GENTLE_RAD_PER_S = 0.5
TOP_RAD_PER_S = 10.0
REACHED_RAD = 0.05


def pose_gap(leader: dict[str, float], follower: dict[str, float]) -> float:
    return max(
        (
            abs(target - follower[name])
            for name, target in leader.items()
            if name in follower
        ),
        default=0.0,
    )


def soft_start_step_ms(elapsed_ms: float, gap_rad: float) -> float:
    if elapsed_ms >= FULL_SPEED_MS or gap_rad < REACHED_RAD:
        return FOLLOW_STEP_MS
    ramp = max(0.0, (elapsed_ms - GENTLE_UNTIL_MS) / (FULL_SPEED_MS - GENTLE_UNTIL_MS))
    speed = GENTLE_RAD_PER_S + ramp * (TOP_RAD_PER_S - GENTLE_RAD_PER_S)
    return max(FOLLOW_STEP_MS, gap_rad / speed * 1000)


class SoftStart:
    def __init__(self) -> None:
        self._since: float | None = None
        self._reached = False

    def restart(self, now_s: float) -> None:
        self._since = now_s
        self._reached = False

    def step_ms(
        self, leader: dict[str, float], measured: dict[str, float], now_s: float
    ) -> float | None:
        if self._since is None:
            return None
        if self._reached:
            return FOLLOW_STEP_MS
        if not set(leader) <= set(measured):
            return None
        step = soft_start_step_ms(
            (now_s - self._since) * 1000, pose_gap(leader, measured)
        )
        self._reached = step <= FOLLOW_STEP_MS
        return step
