/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { JoyState } from './bindings.ts';
import type { DriveFractions } from './panelJoy.ts';

export type PadInput = { stick: 0 | 2 } | { trigger: 4 | 5 } | { button: number };

interface Touch {
    input: PadInput;
    landed: DriveFractions;
    at: DriveFractions;
}

export type Touches = ReadonlyMap<number, Touch>;

export const NO_TOUCH: Touches = new Map();
const AXES = 6;
const BUTTONS = 15;

export const press = (touches: Touches, pointer: number, input: PadInput, at: DriveFractions): Touches =>
    new Map(touches).set(pointer, { input, landed: at, at });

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

const pulledUp = ({ landed, at }: Touch) => Math.max(0, Math.min(1, at.throttle - landed.throttle));

export function joyFromTouches(touches: Touches, deadman: number): JoyState {
    const axes: number[] = Array(AXES).fill(0);
    const buttons: number[] = Array(Math.max(BUTTONS, deadman + 1)).fill(0);
    for (const touch of touches.values()) {
        const { input, at } = touch;
        if ('button' in input) {
            buttons[input.button] = 1;
            continue;
        }
        buttons[deadman] = 1;
        if ('stick' in input) {
            axes[input.stick] = at.steering;
            axes[input.stick + 1] = at.throttle;
        } else {
            axes[input.trigger] = 0 - pulledUp(touch);
        }
    }
    return { axes, buttons };
}
