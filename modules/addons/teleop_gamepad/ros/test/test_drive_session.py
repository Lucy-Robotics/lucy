# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from dataclasses import replace

from lucy_teleop_gamepad.controls import GENERIC_DEFAULTS
from lucy_teleop_gamepad.controls import PROFILE_DEFAULTS
from lucy_teleop_gamepad.drive_session import DriveSession
from lucy_teleop_gamepad.gamepad_mapping import DriveLimits
from lucy_teleop_gamepad.gamepad_mapping import STOP
from lucy_teleop_gamepad.joy_sources import CAR
from lucy_teleop_gamepad.joy_sources import PANEL
import pytest

RB = 5
LB = 4
B = 1
Y = 3
FORWARD = [0.0, 0.5, 1.0, 0.0, 0.0, 1.0]
REST = [0.0, 0.0, 1.0, 0.0, 0.0, 1.0]


def _buttons(*held: int) -> list[int]:
    return [1 if index in held else 0 for index in range(11)]


def _session(enabled: bool = True, controls=GENERIC_DEFAULTS) -> DriveSession:
    session = DriveSession(controls, DriveLimits(max_speed=1.0))
    if enabled:
        session.arm()
        session.on_joy(_buttons(), REST, False)
        session.on_joy(_buttons(), REST, False, PANEL)
    return session


def test_a_new_session_is_disabled_and_never_drives():
    session = DriveSession(GENERIC_DEFAULTS, DriveLimits(max_speed=1.0))
    assert session.on_joy(_buttons(RB), FORWARD, False).drive is None


def test_the_deadman_drives_and_its_release_sends_one_stop():
    session = _session()
    assert session.on_joy(_buttons(RB), FORWARD, False).drive.speed == (
        pytest.approx(0.5)
    )
    assert session.on_joy(_buttons(), FORWARD, False).drive == STOP
    assert session.on_joy(_buttons(), FORWARD, False).drive is None


def test_sticks_at_rest_publish_nothing():
    assert _session().on_joy(_buttons(RB), REST, False).drive is None


def test_the_mux_unlock_follows_a_rebound_deadman():
    session = _session(controls=replace(GENERIC_DEFAULTS, deadman=LB))
    assert not session.on_joy(_buttons(RB), FORWARD, False).unlock
    outcome = session.on_joy(_buttons(LB), FORWARD, False)
    assert outcome.unlock and outcome.drive.speed == pytest.approx(0.5)


def test_the_deadman_unlocks_the_mux_even_while_disabled_for_navigation():
    outcome = _session(enabled=False).on_joy(_buttons(RB), REST, False)
    assert outcome.unlock and outcome.drive is None


def test_a_mapping_change_stops_and_waits_for_the_new_deadman_released():
    session = _session()
    assert session.set_controls(replace(GENERIC_DEFAULTS, deadman=LB)) == STOP
    assert session.enabled
    assert session.on_joy(_buttons(LB), FORWARD, False).drive is None
    session.on_joy(_buttons(), REST, False)
    assert session.on_joy(_buttons(LB), FORWARD, False).drive.speed > 0


def test_arming_waits_for_a_deadman_held_since_before_to_be_released():
    session = DriveSession(GENERIC_DEFAULTS, DriveLimits(max_speed=1.0))
    session.arm()
    assert session.on_joy(_buttons(RB), FORWARD, False).drive is None
    session.on_joy(_buttons(), REST, False)
    assert session.on_joy(_buttons(RB), FORWARD, False).drive.speed > 0


def test_a_mapping_change_while_disabled_sends_nothing():
    assert _session(enabled=False).set_controls(GENERIC_DEFAULTS) is None


def test_the_stop_button_stops_navigation_too_and_waits_for_the_deadman_released():
    session = _session()
    session.on_joy(_buttons(RB), FORWARD, False)
    outcome = session.on_joy(_buttons(RB, B), FORWARD, True)
    assert outcome.drive == STOP and outcome.navigation_request is False
    assert session.enabled
    assert session.on_joy(_buttons(RB), FORWARD, False).drive is None
    session.on_joy(_buttons(), REST, False)
    assert session.on_joy(_buttons(RB), FORWARD, False).drive.speed > 0


def test_speed_up_acts_once_per_press():
    session = _session()
    session.limits = DriveLimits(max_speed=1.0, speed_scale=0.5)
    assert session.on_joy(_buttons(Y), REST, False).status_changed
    session.on_joy(_buttons(Y), REST, False)
    assert session.limits.speed_scale == pytest.approx(0.6)


def test_press_actions_other_than_stop_need_the_gamepad_enabled():
    session = _session(enabled=False)
    session.limits = DriveLimits(max_speed=1.0, speed_scale=0.5)
    session.on_joy(_buttons(Y), REST, False)
    assert session.limits.speed_scale == pytest.approx(0.5)


def test_navigation_toggle_asks_for_the_opposite_state():
    session = _session(controls=replace(GENERIC_DEFAULTS, navigation_toggle=7))
    assert session.on_joy(_buttons(7), REST, True).navigation_request is False
    session.on_joy(_buttons(), REST, False)
    assert session.on_joy(_buttons(7), REST, False).navigation_request is True


def test_the_timer_repeats_the_command_while_its_source_is_active():
    session = _session()
    command = session.on_joy(_buttons(RB), FORWARD, False, PANEL).drive
    assert session.tick(PANEL) == command
    assert session.tick(None) == STOP
    assert session.tick(None) is None and not session.deadman


def test_a_source_taking_over_stops_the_repeat_of_the_other():
    session = _session()
    session.on_joy(_buttons(RB), FORWARD, False, PANEL)
    assert session.tick(CAR) == STOP


def test_an_inactive_source_never_drives_but_its_stop_button_works():
    session = _session()
    outcome = session.on_joy(_buttons(RB), FORWARD, False, CAR, active=False)
    assert outcome.drive is None and outcome.unlock
    session.on_joy(_buttons(), REST, False, CAR, active=False)
    assert session.on_joy(_buttons(B), REST, False, CAR, active=False).drive == STOP
    assert session.on_joy(_buttons(RB), FORWARD, False).drive is None


def test_button_edges_are_tracked_per_source():
    session = _session()
    session.limits = DriveLimits(max_speed=1.0, speed_scale=0.5)
    session.on_joy(_buttons(Y), REST, False, CAR)
    session.on_joy(_buttons(Y), REST, False, PANEL)
    assert session.limits.speed_scale == pytest.approx(0.7)


def test_a_disabled_session_never_drives_from_the_panel():
    session = _session(enabled=False)
    assert session.on_joy(_buttons(RB), FORWARD, False, PANEL).drive is None
    assert session.tick(PANEL) is None


L1 = 4
CIRCLE = 1


def _pedals(throttle: float = 0.0, reverse: float = 0.0, left: float = 0.0) -> list:
    """Triggers as joy_node reads them: 1 released, -1 fully pressed."""
    return [left, 0.0, 1 - 2 * reverse, 0.0, 0.0, 1 - 2 * throttle]


def _rocket(*held, source=PANEL, session=None, **pedals):
    session = session or _session(controls=PROFILE_DEFAULTS["playstation"])
    outcome = session.on_joy(_buttons(*held), _pedals(**pedals), False, source)
    return session, outcome


def test_the_right_trigger_drives_and_the_left_one_reverses():
    session, outcome = _rocket(L1, throttle=0.5, left=1.0)
    assert outcome.drive.speed == pytest.approx(0.5)
    assert outcome.drive.steering_angle == pytest.approx(0.34)
    assert _rocket(L1, reverse=1.0, session=session)[1].drive.speed == (
        pytest.approx(-0.8)
    )


def test_boost_goes_flat_out_and_lasts_until_the_trigger_is_let_go():
    session, outcome = _rocket(L1, CIRCLE, throttle=0.2)
    assert outcome.drive.speed == pytest.approx(4.0) and outcome.status_changed
    # Circle released, R2 still pressed: the speed stays.
    assert _rocket(L1, throttle=0.2, session=session)[1].drive.speed == (
        pytest.approx(4.0)
    )
    assert _rocket(L1, session=session)[1].drive == STOP
    assert _rocket(L1, throttle=0.2, session=session)[1].drive.speed == (
        pytest.approx(0.2)
    )


def test_boost_alone_or_backward_never_drives_forward():
    assert _rocket(L1, CIRCLE)[1].drive is None
    assert _rocket(L1, CIRCLE, reverse=1.0)[1].drive.speed == pytest.approx(-0.8)


@pytest.mark.parametrize("ended_by", ["deadman", "reverse", "silence"])
def test_boost_ends_with_the_deadman_reverse_or_a_silent_source(ended_by):
    session, _ = _rocket(L1, CIRCLE, throttle=1.0)
    if ended_by == "deadman":
        assert _rocket(throttle=1.0, session=session)[1].drive == STOP
    elif ended_by == "reverse":
        _rocket(L1, throttle=1.0, reverse=0.5, session=session)
    else:
        assert session.tick(None) == STOP
    assert not session.boosting
    assert _rocket(L1, throttle=1.0, session=session)[1].drive.speed == (
        pytest.approx(1.0)
    )


def test_the_speed_scale_limits_the_boost_too():
    session = _session(controls=PROFILE_DEFAULTS["playstation"])
    session.limits = DriveLimits(max_speed=1.0, speed_scale=0.25)
    outcome = _rocket(L1, CIRCLE, throttle=1.0, session=session)[1]
    assert outcome.drive.speed == pytest.approx(1.0)


def test_a_car_trigger_never_touched_reads_half_and_does_not_drive():
    session = _session(controls=PROFILE_DEFAULTS["xbox"])
    untouched = [0.0] * 6
    assert session.on_joy(_buttons(L1), untouched, False).drive is None
    _rocket(L1, source=CAR, session=session)
    assert _rocket(L1, throttle=0.5, source=CAR, session=session)[1].drive.speed == (
        pytest.approx(0.5)
    )


def test_a_gamepad_plugged_back_waits_for_its_triggers_again():
    session, _ = _rocket(source=CAR)
    reverse_untouched = [0.0, 0.0, 0.0, 0.0, 0.0, 1.0]
    session.tick(CAR)
    session.tick(None)
    session.on_joy(_buttons(), reverse_untouched, False)
    assert session.on_joy(_buttons(L1), reverse_untouched, False).drive is None
    _rocket(source=CAR, session=session)
    assert _rocket(L1, throttle=0.5, source=CAR, session=session)[1].drive.speed == (
        pytest.approx(0.5)
    )
