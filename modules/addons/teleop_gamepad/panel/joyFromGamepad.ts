/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { JoyState } from './bindings.ts';

export interface GamepadSnapshot {
    mapping: string;
    axes: readonly number[];
    buttons: readonly { pressed: boolean; value: number }[];
}

// joy_node button index -> W3C standard button, in the evdev order of xpad and hid-playstation.
const XBOX_BUTTONS = [0, 1, 2, 3, 4, 5, 8, 9, 16, 10, 11];
const PLAYSTATION_BUTTONS = [0, 1, 3, 2, 4, 5, 6, 7, 8, 9, 16, 10, 11];

/**
 * The browser gamepad as joy_node on the car would publish it: sticks up and left positive,
 * triggers 1 at rest and -1 fully pressed, D-pad left and up positive.
 * A pad without the standard mapping passes its raw indices through.
 */
export function joyFromGamepad(pad: GamepadSnapshot, controller: string): JoyState {
    const pressed = (index: number) => (pad.buttons[index]?.pressed ? 1 : 0);
    if (pad.mapping !== 'standard') {
        return { axes: [...pad.axes], buttons: pad.buttons.map((_, index) => pressed(index)) };
    }
    const order = controller === 'playstation' ? PLAYSTATION_BUTTONS : XBOX_BUTTONS;
    const stick = (index: number) => 0 - (pad.axes[index] ?? 0);
    const trigger = (index: number) => 1 - 2 * (pad.buttons[index]?.value ?? 0);
    return {
        axes: [stick(0), stick(1), trigger(6), stick(2), stick(3), trigger(7), pressed(14) - pressed(15),
            pressed(12) - pressed(13)],
        buttons: order.map(pressed),
    };
}
