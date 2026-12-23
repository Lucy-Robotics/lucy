# Copyright 2026 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from collections.abc import Sequence

A, B, X, Y, BACK, GUIDE, START, LEFT_STICK, RIGHT_STICK, LB, RB = range(11)
UP, DOWN, LEFT, RIGHT = range(11, 15)
LEFT_TRIGGER, RIGHT_TRIGGER = 4, 5


def joy_from_game_controller(
    axes: Sequence[float], buttons: Sequence[int], controller: str
) -> tuple[list[float], list[int]]:
    left, right = axes[LEFT_TRIGGER], axes[RIGHT_TRIGGER]
    if controller == "playstation":
        face = [buttons[A], buttons[B], buttons[Y], buttons[X]]
        triggers = [int(left < 0), int(right < 0)]
    else:
        face = [buttons[A], buttons[B], buttons[X], buttons[Y]]
        triggers = []
    rest = (BACK, START, GUIDE, LEFT_STICK, RIGHT_STICK)
    return (
        [
            axes[0],
            axes[1],
            1.0 + 2.0 * left,
            axes[2],
            axes[3],
            1.0 + 2.0 * right,
            float(buttons[LEFT] - buttons[RIGHT]),
            float(buttons[UP] - buttons[DOWN]),
        ],
        [
            *face,
            buttons[LB],
            buttons[RB],
            *triggers,
            *(buttons[button] for button in rest),
        ],
    )
