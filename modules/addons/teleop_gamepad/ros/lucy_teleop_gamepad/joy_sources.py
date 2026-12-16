# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

CAR = "car"
PANEL = "panel"
# The watchdog: a source silent for longer stops the car.
STALE_AFTER = 0.2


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
