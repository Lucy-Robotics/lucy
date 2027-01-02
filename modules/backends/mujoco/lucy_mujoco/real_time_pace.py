# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from collections.abc import Callable
import time

# A slow computer must still answer within the 250 ms heartbeat of the hardware interface.
MAX_CATCH_UP_S = 0.05


class RealTimePace:

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._started = clock()
        self._dropped = 0.0

    def due(self, simulated_s: float) -> float:
        due = self._clock() - self._started - self._dropped
        too_late = max(0.0, due - simulated_s - MAX_CATCH_UP_S)
        self._dropped += too_late
        return due - too_late

    def real_time_factor(self, simulated_s: float) -> float:
        return simulated_s / (self._clock() - self._started)
