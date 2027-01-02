# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_mujoco.real_time_pace import MAX_CATCH_UP_S
from lucy_mujoco.real_time_pace import RealTimePace
import pytest


class Clock:

    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def test_the_simulation_follows_the_clock():
    clock = Clock()
    pace = RealTimePace(clock)
    clock.now += 0.02
    assert pace.due(0.0) == pytest.approx(0.02)
    assert pace.real_time_factor(0.02) == pytest.approx(1.0)


def test_time_too_late_to_catch_up_is_dropped_for_good():
    clock = Clock()
    pace = RealTimePace(clock)
    clock.now += 1.0
    reached = pace.due(0.0)
    assert reached == pytest.approx(MAX_CATCH_UP_S)
    clock.now += 0.01
    assert pace.due(reached) == pytest.approx(reached + 0.01)
