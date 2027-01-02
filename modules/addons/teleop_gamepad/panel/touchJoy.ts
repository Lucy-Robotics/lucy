/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { JoyState } from './bindings.ts';
import type { DriveFractions } from './panelJoy.ts';

export type PadInput = { stick: 0 | 2 } | { trigger: 4 | 5 } | { button: number };

interface Touch {
    input: PadInput;
    from: number;
    landed: DriveFractions;
    at: DriveFractions;
}

export type Touches = ReadonlyMap<number, Touch>;

export const NO_TOUCH: Touches = new Map();
const AXES = 6;
const FIRST_TRIGGER = 4;
const BUTTONS = 15;

export const press = (touches: Touches, pointer: number, input: PadInput, at: DriveFractions, from = 0): Touches =>
    new Map(touches).set(pointer, { input, from, landed: at, at });

export function slide(touches: Touches, pointer: number, at: DriveFractions): Touches {
    const touch = touches.get(pointer);
    return touch ? new Map(touches).set(pointer, { ...touch, at }) : touches;
}

export function lift(touches: Touches, pointer: number): Touches {
    if (!touches.has(pointer)) return touches;
    const left = new Map(touches);
    left.delete(pointer);
    return left;
}

const pulledDown = ({ from, landed, at }: Touch) => Math.max(0, Math.min(1, from + landed.throttle - at.throttle));

export interface PadRest {
    deadman: number;
    movers?: number[];
    pulls?: Record<number, number>;
}

export function joyFromTouches(touches: Touches, { deadman, movers = [], pulls = {} }: PadRest): JoyState {
    const axes: number[] = Array.from({ length: AXES }, (_, axis) => 0 - (axis < FIRST_TRIGGER ? 0 : pulls[axis] ?? 0));
    const buttons: number[] = Array(Math.max(BUTTONS, deadman + 1)).fill(0);
    for (const touch of touches.values()) {
        const { input, at } = touch;
        if ('button' in input) {
            buttons[input.button] = 1;
            if (movers.includes(input.button)) buttons[deadman] = 1;
            continue;
        }
        buttons[deadman] = 1;
        if ('stick' in input) {
            axes[input.stick] = at.steering;
            axes[input.stick + 1] = at.throttle;
        } else {
            axes[input.trigger] = 0 - pulledDown(touch);
        }
    }
    return { axes, buttons };
}
