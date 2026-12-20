# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

"""Keep simulated time on the wall clock, which the controllers run on."""

from __future__ import annotations

from collections.abc import Callable
import time

# Simulated at most this far in one go, so a slow computer still answers within the 250 ms
# the hardware interface waits for a heartbeat.
MAX_CATCH_UP_S = 0.05


class RealTimePace:

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._started = clock()
        self._dropped = 0.0

    def due(self, simulated_s: float) -> float:
        """Return the simulated time to reach now; time too late to catch up is dropped."""
        due = self._clock() - self._started - self._dropped
        too_late = max(0.0, due - simulated_s - MAX_CATCH_UP_S)
        self._dropped += too_late
        return due - too_late

    def real_time_factor(self, simulated_s: float) -> float:
        return simulated_s / (self._clock() - self._started)
