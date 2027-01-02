/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { JoyState } from './bindings.ts';
import type { JawGoal } from './jointSpeeds.ts';
import { triggerAxis, type DriveControls, type DriveFractions } from './panelJoy.ts';

type StickAxes = [x: number, y: number];
export type PadInput = { stick: StickAxes } | { trigger: 4 | 5 } | { button: number };

interface Touch {
    input: PadInput;
    from: number;
    landed: DriveFractions;
    at: DriveFractions;
}

export type Touches = ReadonlyMap<number, Touch>;

export const NO_TOUCH: Touches = new Map();
const AXES = 6;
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

const clamped = (pull: number) => Math.max(0, Math.min(1, pull));
const slidUp = ({ landed, at }: Touch) => at.throttle - landed.throttle;

export function fingerOn(touches: Touches, axis: number, jaws: Record<number, JawGoal> = {}): number | null {
    const touch = [...touches.values()].find(({ input }) => 'trigger' in input && input.trigger === axis);
    if (!touch) return null;
    return clamped(axis in jaws ? touch.from + slidUp(touch) / 2 : slidUp(touch));
}

export interface PadRest {
    deadman: number;
    movers?: number[];
    jaws?: Record<number, JawGoal>;
    inverted?: number[];
}

export function stickAxes(first: 0 | 2, drive?: DriveControls): StickAxes {
    const second = first + 1;
    const isCrossed = drive && (drive.steering.axis === second || (!drive.reverse && drive.throttle.axis === first));
    return isCrossed ? [second, first] : [first, second];
}

export function joyFromTouches(touches: Touches, { deadman, movers = [], jaws = {}, inverted = [] }: PadRest): JoyState {
    const axes: number[] = Array(AXES).fill(0);
    for (const axis of [4, 5]) {
        const pull = fingerOn(touches, axis, jaws);
        const jaw = jaws[axis];
        const pulled = jaw ? jaw.deadzone + (pull ?? jaw.closed) * (1 - jaw.deadzone) : pull ?? 0;
        axes[axis] = triggerAxis({ invert: inverted.includes(axis) }, pulled);
    }
    const pressed = [...touches.values()].map(({ input }) => ('button' in input ? input.button : 0));
    const buttons: number[] = Array(Math.max(BUTTONS, 1 + Math.max(deadman, ...pressed))).fill(0);
    for (const touch of touches.values()) {
        const { input, at } = touch;
        if ('button' in input) {
            buttons[input.button] = 1;
            if (movers.includes(input.button)) buttons[deadman] = 1;
            continue;
        }
        buttons[deadman] = 1;
        if ('stick' in input) {
            const [x, y] = input.stick;
            axes[x] = at.steering;
            axes[y] = at.throttle;
        }
    }
    return { axes, buttons };
}
