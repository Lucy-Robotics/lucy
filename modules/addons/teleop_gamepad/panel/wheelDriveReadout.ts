/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export function stringParam(params: Record<string, unknown>, key: string, fallback: string): string {
    const value = params[key];
    return typeof value === 'string' && value ? value : fallback;
}

export const degrees = (radians: number) => `${((radians * 180) / Math.PI).toFixed(1)}°`;
