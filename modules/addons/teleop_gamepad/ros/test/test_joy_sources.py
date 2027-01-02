# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_teleop_gamepad.joy_sources import active_source
from lucy_teleop_gamepad.joy_sources import CAR
from lucy_teleop_gamepad.joy_sources import JoySample
from lucy_teleop_gamepad.joy_sources import lock_open
from lucy_teleop_gamepad.joy_sources import PANEL
from lucy_teleop_gamepad.joy_sources import PanelDelay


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


PAGE_CLOCK = 1_800_000_000.0  # far from the robot's monotonic clock


def test_inputs_held_back_by_the_network_are_late_and_the_next_ones_are_not():
    delay = PanelDelay()
    assert not delay.late(10.0, PAGE_CLOCK)
    assert not delay.late(10.15, PAGE_CLOCK + 0.05)
    # A 2 s cut: everything sent meanwhile arrives at 12.1.
    held_back = [delay.late(12.1, PAGE_CLOCK + sent / 10) for sent in range(1, 22)]
    assert held_back == [True] * 18 + [False] * 3
    assert not delay.late(12.15, PAGE_CLOCK + 2.15)


def test_a_clock_drift_over_a_long_drive_is_not_a_delay():
    delay = PanelDelay()
    drift = 1 + 5e-5
    assert not any(delay.late(t * drift, PAGE_CLOCK + t) for t in range(0, 7200, 5))


def test_a_page_clock_that_stopped_while_the_mac_slept_is_trusted_again_after_1_s():
    delay = PanelDelay()
    assert not delay.late(10.0, PAGE_CLOCK)
    # 60 s of sleep that the page clock did not count.
    arrivals = [70.0 + k * 0.05 for k in range(30)]
    late = [delay.late(t, PAGE_CLOCK + t - 70.0 + 0.05) for t in arrivals]
    assert late[0] and not late[-1]
    assert sum(late) <= 21  # about 1 s at 20 Hz


def test_a_client_that_does_not_stamp_its_messages_is_never_late():
    delay = PanelDelay()
    assert not delay.late(1.0, 0.0)
    assert not delay.late(9.0, 0.0)
