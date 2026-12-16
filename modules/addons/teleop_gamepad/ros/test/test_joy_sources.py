# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_teleop_gamepad.joy_sources import active_source
from lucy_teleop_gamepad.joy_sources import CAR
from lucy_teleop_gamepad.joy_sources import JoySample
from lucy_teleop_gamepad.joy_sources import lock_open
from lucy_teleop_gamepad.joy_sources import PANEL


def test_no_messages_means_no_source_and_a_closed_lock():
    assert active_source(1.0, {}) is None
    assert not lock_open(1.0, {})


def test_the_panel_drives_while_the_car_gamepad_deadman_is_released():
    samples = {CAR: JoySample(1.0, False), PANEL: JoySample(1.0, True)}
    assert active_source(1.0, samples) == PANEL


def test_the_car_gamepad_deadman_wins_over_the_panel():
    samples = {CAR: JoySample(1.0, True), PANEL: JoySample(1.0, True)}
    assert active_source(1.0, samples) == CAR


def test_a_panel_silent_for_over_0_2_s_is_ignored():
    samples = {PANEL: JoySample(1.0, True)}
    assert active_source(1.2, samples) == PANEL
    assert active_source(1.21, samples) is None


def test_a_stale_car_deadman_does_not_hide_the_panel():
    samples = {CAR: JoySample(0.5, True), PANEL: JoySample(1.0, False)}
    assert active_source(1.0, samples) == PANEL


def test_the_lock_stays_open_0_2_s_after_the_last_deadman_sample():
    samples = {PANEL: JoySample(1.0, True)}
    assert lock_open(1.15, samples)
    assert not lock_open(1.25, samples)


def test_a_released_deadman_closes_the_lock_at_once():
    assert not lock_open(1.0, {PANEL: JoySample(1.0, False)})
