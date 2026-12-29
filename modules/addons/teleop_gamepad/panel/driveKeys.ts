/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { DriveFractions } from './panelJoy.ts';

export type DriveKey = 'forward' | 'reverse' | 'left' | 'right';

export const DRIVE_KEYS: Record<string, DriveKey> = {
    KeyW: 'forward', ArrowUp: 'forward',
    KeyS: 'reverse', ArrowDown: 'reverse',
    KeyA: 'left', ArrowLeft: 'left',
    KeyD: 'right', ArrowRight: 'right',
};
export const THROTTLE_RAMP_S = 0.6;
export const STEERING_RAMP_S = 0.25;
export const REST: DriveFractions = { throttle: 0, steering: 0 };

const approach = (value: number, target: number, step: number) =>
    value < target ? Math.min(target, value + step) : Math.max(target, value - step);

/** One step of racing-game keys: full after the ramp time; throttle drops to 0 at once when released or reversed. */
export function rampDrive(state: DriveFractions, keys: ReadonlySet<DriveKey>, dt: number): DriveFractions {
    const throttleTarget = Number(keys.has('forward')) - Number(keys.has('reverse'));
    const steeringTarget = Number(keys.has('left')) - Number(keys.has('right'));
    const throttle = throttleTarget * state.throttle <= 0 ? 0 : state.throttle;
    return {
        throttle: approach(throttle, throttleTarget, dt / THROTTLE_RAMP_S),
        steering: approach(state.steering, steeringTarget, dt / STEERING_RAMP_S),
    };
}

/** With Cmd held, a Mac never tells that a key was released. */
export function isShortcut(event: Pick<KeyboardEvent, 'metaKey' | 'ctrlKey' | 'altKey'>): boolean {
    return event.metaKey || event.ctrlKey || event.altKey;
}

/** Keys typed in a text field are not driving. */
export function isTyping(target: EventTarget | null): boolean {
    const element = target as HTMLElement | null;
    return !!element && (element.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(element.tagName));
}
