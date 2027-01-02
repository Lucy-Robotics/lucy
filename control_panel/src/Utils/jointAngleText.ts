/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { radianToDegree } from './math.utils.ts';

export function toShownAngle(rad: number, showDegrees: boolean): number {
    return showDegrees ? Math.round(radianToDegree(rad) * 10) / 10 : Math.round(rad * 1000) / 1000;
}

export function shownAngleText(shown: number, showDegrees: boolean): string {
    const digits = showDegrees ? 1 : 3;
    const withoutMinusZero = Number(shown.toFixed(digits)) + 0;
    return `${withoutMinusZero.toFixed(digits)}${showDegrees ? '°' : ' rad'}`;
}
