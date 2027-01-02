# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

import json

from car import CAR
from lucy_teleop_gamepad.controls import load_settings
from lucy_teleop_gamepad.controls import parse_controls as _parse
from lucy_teleop_gamepad.controls import pressed
from lucy_teleop_gamepad.controls import save_settings
from lucy_teleop_gamepad.controls import settings_files
from lucy_teleop_gamepad.controls import step_speed_scale
import pytest


GENERIC_DEFAULTS = CAR.defaults["generic"]


def parse_controls(text, controller):
    return _parse(text, controller, CAR.actions, CAR.defaults)


def _controls(**changes) -> str:
    return json.dumps({**GENERIC_DEFAULTS, **changes})


def test_empty_controls_give_the_profile_defaults():
    assert parse_controls("", "playstation") == CAR.defaults["playstation"]


def test_the_defaults_round_trip_through_json():
    assert parse_controls(_controls(), "xbox") == GENERIC_DEFAULTS


def test_an_unknown_controller_is_rejected():
    with pytest.raises(ValueError, match="unknown controller"):
        parse_controls("", "wiimote")


def test_the_deadman_must_be_bound():
    with pytest.raises(ValueError, match="deadman must be bound"):
        parse_controls(_controls(deadman=None), "xbox")


def test_a_button_used_twice_names_both_actions():
    with pytest.raises(ValueError, match="deadman and stop"):
        parse_controls(_controls(stop=5), "xbox")


def test_an_axis_used_twice_is_rejected():
    steering = {"axis": 1, "invert": False, "deadzone": 0.05}
    with pytest.raises(ValueError, match="throttle and steering"):
        parse_controls(_controls(steering=steering), "xbox")


@pytest.mark.parametrize("index", [-1, 1.5, True, "5"])
def test_only_non_negative_integer_indices_are_accepted(index):
    with pytest.raises(ValueError, match="speed_up"):
        parse_controls(_controls(speed_up=index), "xbox")


def test_a_deadzone_of_one_or_more_is_rejected():
    throttle = {"axis": 1, "invert": False, "deadzone": 1.0}
    with pytest.raises(ValueError, match="throttle deadzone"):
        parse_controls(_controls(throttle=throttle), "xbox")


def test_an_unknown_action_is_rejected():
    with pytest.raises(ValueError, match="unknown action jump"):
        parse_controls(_controls(jump=0), "xbox")


def test_optional_actions_can_be_unbound():
    assert parse_controls(_controls(stop=None), "xbox")["stop"] is None


def test_a_press_counts_once_while_the_button_is_held():
    assert pressed([0, 0], [0, 1], 1)
    assert not pressed([0, 1], [0, 1], 1)
    assert not pressed([0, 0], [0, 1], None)
    assert not pressed([0, 0], [0, 1], 7)


def test_the_speed_scale_steps_by_a_tenth_and_stays_within_zero_to_one():
    assert step_speed_scale(0.5, 1) == 0.6
    assert step_speed_scale(0.95, 1) == 1.0
    assert step_speed_scale(0.05, -1) == 0.0


def test_each_robot_has_its_own_settings_in_the_lucy_state_dir():
    own, shared_before = settings_files("some_robot", {"XDG_STATE_HOME": "/state"})
    assert own.as_posix() == "/state/lucy/gamepad/some_robot.json"
    assert shared_before.as_posix() == "/state/lucy/gamepad.json"


def test_saved_settings_load_back(tmp_path):
    path = tmp_path / "lucy" / "gamepad" / "some_robot.json"
    controls = parse_controls(_controls(deadman=4), "playstation")
    save_settings(path, "playstation", controls)
    assert load_settings(path, CAR.actions, CAR.defaults) == ("playstation", controls)


def test_settings_saved_before_triggers_existed_still_load():
    old = dict(GENERIC_DEFAULTS)
    del old["reverse"], old["boost"]
    assert parse_controls(json.dumps(old), "xbox") == GENERIC_DEFAULTS


def test_every_controller_default_is_a_valid_mapping():
    for controller, controls in CAR.defaults.items():
        assert parse_controls(json.dumps(controls), controller) == controls
