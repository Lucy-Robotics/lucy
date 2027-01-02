# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

CAR = "car"
PANEL = "panel"
# The watchdog: a source silent for longer stops the car.
STALE_AFTER = 0.2
# Seconds two clocks may drift apart per second.
CLOCK_DRIFT = 1e-4
# Late for longer than this is a clock step (the Mac slept), not inputs held back.
CLOCK_STEP_AFTER = 1.0


@dataclass(frozen=True)
class JoySample:
    stamp: float
    deadman: bool


def fresh(sample: JoySample | None, now: float) -> bool:
    return sample is not None and now - sample.stamp <= STALE_AFTER


def active_source(now: float, samples: Mapping[str, JoySample]) -> str | None:
    car, panel = samples.get(CAR), samples.get(PANEL)
    if fresh(car, now) and car.deadman:
        return CAR
    if fresh(panel, now):
        return PANEL
    return CAR if fresh(car, now) else None


def lock_open(now: float, samples: Mapping[str, JoySample]) -> bool:
    return any(fresh(sample, now) and sample.deadman for sample in samples.values())


class PanelDelay:
    """
    How much later than its fastest message a panel message arrives.

    The page and the robot do not share a clock, so only the difference counts. After a
    Wi-Fi cut the network delivers every input it held back, and those are late.
    """

    def __init__(self) -> None:
        self._fastest: float | None = None
        self._updated = 0.0
        self._late_since: float | None = None

    def late(self, now: float, sent: float) -> bool:
        if not sent:  # a client that does not stamp its messages
            return False
        offset = now - sent
        if self._fastest is not None:
            self._fastest += CLOCK_DRIFT * (now - self._updated)
        self._updated = now
        if self._fastest is None or offset < self._fastest:
            self._fastest = offset
        if offset - self._fastest <= STALE_AFTER:
            self._late_since = None
            return False
        if self._late_since is None:
            self._late_since = now
        if now - self._late_since > CLOCK_STEP_AFTER:
            self._fastest, self._late_since = offset, None
            return False
        return True
