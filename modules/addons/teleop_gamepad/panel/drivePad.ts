/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { DriveFractions } from './panelJoy.ts';

const clamp = (value: number) => Math.max(-1, Math.min(1, value));

/** Pointer position in the pad: up is forward, left steers left. */
export function padFractions(
    rect: { left: number; top: number; width: number; height: number },
    x: number,
    y: number,
): DriveFractions {
    return {
        throttle: clamp((rect.top + rect.height / 2 - y) / (rect.height / 2)) + 0,
        steering: clamp((rect.left + rect.width / 2 - x) / (rect.width / 2)) + 0,
    };
}
