/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { JoyState } from './bindings.ts';

export interface GamepadSnapshot {
    mapping: string;
    axes: readonly number[];
    buttons: readonly { pressed: boolean; value: number }[];
}

// game_controller_node button index -> W3C standard button. The D-pad is four buttons, not axes.
const STANDARD_BUTTONS = [0, 1, 2, 3, 8, 16, 9, 10, 11, 4, 5, 12, 13, 14, 15];

/**
 * The browser gamepad as game_controller_node on the car would publish it: sticks up and left positive,
 * triggers 0 at rest and -1 fully pressed. A pad without the standard mapping passes its raw indices through.
 */
export function joyFromGamepad(pad: GamepadSnapshot): JoyState {
    const pressed = (index: number) => (pad.buttons[index]?.pressed ? 1 : 0);
    if (pad.mapping !== 'standard') {
        return { axes: [...pad.axes], buttons: pad.buttons.map((_, index) => pressed(index)) };
    }
    const stick = (index: number) => 0 - (pad.axes[index] ?? 0);
    const trigger = (index: number) => 0 - (pad.buttons[index]?.value ?? 0);
    return {
        axes: [stick(0), stick(1), stick(2), stick(3), trigger(6), trigger(7)],
        buttons: STANDARD_BUTTONS.map(pressed),
    };
}
