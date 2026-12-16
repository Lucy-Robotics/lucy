/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const EMPTY_CELL_VOLTS = 3.3;
const FULL_CELL_VOLTS = 4.2;

export function batteryPercent(volts: number, cells: number): number {
    const fraction = (volts / cells - EMPTY_CELL_VOLTS) / (FULL_CELL_VOLTS - EMPTY_CELL_VOLTS);
    return Math.round(Math.max(0, Math.min(1, fraction)) * 100);
}

/** Inverse of the VESC mapping servo = gain * angle + offset. */
export function steeringAngle(servo: number, gain: number, offset: number): number {
    return (servo - offset) / gain;
}

export function numberParam(params: Record<string, unknown>, key: string, fallback: number): number {
    const value = params[key];
    return typeof value === 'number' && Number.isFinite(value) ? value : fallback;
}

export function stringParam(params: Record<string, unknown>, key: string, fallback: string): string {
    const value = params[key];
    return typeof value === 'string' && value ? value : fallback;
}

export const degrees = (radians: number) => `${((radians * 180) / Math.PI).toFixed(1)}°`;
