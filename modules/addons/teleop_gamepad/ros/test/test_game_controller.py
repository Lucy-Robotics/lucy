# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from lucy_teleop_gamepad.controls import PROFILE_DEFAULTS
from lucy_teleop_gamepad.game_controller import joy_from_game_controller
import pytest

CROSS, CREATE, L1, DPAD_LEFT = 0, 4, 9, 13


def joy(controller="playstation", pressed=(), axes=(0.0,) * 6):
    buttons = [int(button in pressed) for button in range(21)]
    return joy_from_game_controller(axes, buttons, controller)


def test_a_pad_at_rest_reads_its_triggers_released():
    axes, buttons = joy()
    assert axes == [0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
    assert not any(buttons)


@pytest.mark.parametrize("controller", ["xbox", "playstation"])
def test_l1_is_the_deadman_and_create_is_not(controller):
    deadman = PROFILE_DEFAULTS[controller].deadman
    assert joy(controller, [L1])[1][deadman] == 1
    assert joy(controller, [CREATE])[1][deadman] == 0
    assert joy(controller, [CROSS])[1][PROFILE_DEFAULTS[controller].stop] == 1


def test_r2_is_the_throttle_l2_the_reverse_and_the_right_stick_neither():
    controls = PROFILE_DEFAULTS["playstation"]
    axes, _ = joy(axes=(0.5, 0.0, 0.7, 0.0, 0.0, -1.0))
    assert axes[controls.throttle.axis] == -1.0
    assert axes[controls.reverse.axis] == 1.0
    assert axes[controls.steering.axis] == 0.5
    assert joy(axes=(0.0,) * 4 + (-1.0, 0.0))[0][controls.reverse.axis] == -1.0


@pytest.mark.parametrize("controller, count", [("xbox", 11), ("playstation", 13)])
def test_square_and_triangle_keep_their_actions(controller, count):
    square, triangle = 2, 3
    controls = PROFILE_DEFAULTS[controller]
    assert joy(controller, [square])[1][controls.speed_down] == 1
    assert joy(controller, [triangle])[1][controls.speed_up] == 1
    assert len(joy(controller)[1]) == count


def test_the_d_pad_reads_left_as_positive():
    assert joy(pressed=[DPAD_LEFT])[0][6] == 1.0
