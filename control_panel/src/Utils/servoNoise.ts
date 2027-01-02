/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const SERVO_TICK_RAD = (2 * Math.PI) / 4096;

export const ANGLE_NOISE_RAD = 2 * SERVO_TICK_RAD;
export const LOAD_NOISE = 0.02;

export const withinNoise = (shown: number | undefined, next: number, noise: number) =>
    shown !== undefined && Math.abs(next - shown) <= noise;

export const samePoseWithinNoise = (shown: Record<string, number>, next: Record<string, number>) => {
    const names = Object.keys(next);
    return names.length === Object.keys(shown).length
        && names.every((name) => withinNoise(shown[name], next[name], ANGLE_NOISE_RAD));
};
