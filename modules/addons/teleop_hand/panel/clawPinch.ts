/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { clamp, distance3D, type Point3D } from './geometry.ts';

const WRIST = 0;
const THUMB_TIP = 4;
const MIDDLE_MCP = 9;
const FINGER_TIPS = [8, 12, 16, 20];

export const PINCHED_AT = 0.45;
export const OPEN_AT = 1.6;

export function pinchSpread(hand: readonly Point3D[]): number {
    const tips = FINGER_TIPS.map((i) => hand[i]);
    const meanTip: Point3D = {
        x: tips.reduce((sum, p) => sum + p.x, 0) / tips.length,
        y: tips.reduce((sum, p) => sum + p.y, 0) / tips.length,
        z: tips.reduce((sum, p) => sum + p.z, 0) / tips.length,
    };
    const handSize = distance3D(hand[WRIST], hand[MIDDLE_MCP]);
    return handSize > 0 ? distance3D(hand[THUMB_TIP], meanTip) / handSize : 0;
}

export function clawOpenness(hand: readonly Point3D[]): number {
    return (clamp(pinchSpread(hand), PINCHED_AT, OPEN_AT) - PINCHED_AT) / (OPEN_AT - PINCHED_AT);
}
