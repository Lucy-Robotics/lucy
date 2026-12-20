/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { actuatorNamed, type BoardRow, type HardwareDoc } from './boardsModel.ts';

export const TRAVEL_DEG: Record<string, number> = { '180': 180, '270': 270, '300': 300 };
export const INITIAL_REACH_DEG = 30;
export const MIN_SPAN_DEG = 1;
export const SPEED_DEG_PER_S = 40;
export const MIN_JOG_MS = 300;

export interface Marks {
    min: number;
    max: number;
    rest: number;
}

export interface SetupState extends Marks {
    position: number | null;
}

export interface JogWindow {
    min: number;
    max: number;
}

const toDeg = (rad: number) => (rad * 180) / Math.PI;
const toRad = (deg: number) => (deg * Math.PI) / 180;
const round = (value: number) => Math.round(value * 100) / 100;
const clamp = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high);

export function travelOf(servoType: string): number {
    return TRAVEL_DEG[servoType] ?? TRAVEL_DEG['180'];
}

export function initialRestDeg(doc: HardwareDoc, rowId: string): number {
    const row = actuatorNamed(doc, rowId);
    const travel = travelOf(String(row.servo_type ?? '180'));
    const rest = typeof row.default === 'number' ? toDeg(row.default) : travel / 2;
    return round(clamp(rest, 0, travel));
}

export function startSetup(doc: HardwareDoc, rowId: string): SetupState {
    const travel = travelOf(String(actuatorNamed(doc, rowId).servo_type ?? '180'));
    const rest = initialRestDeg(doc, rowId);
    return {
        min: Math.max(0, rest - INITIAL_REACH_DEG),
        max: Math.min(travel, rest + INITIAL_REACH_DEG),
        rest,
        position: null,
    };
}

function keepInside(state: SetupState): SetupState {
    return {
        ...state,
        rest: clamp(state.rest, state.min, state.max),
        position: state.position === null ? null : clamp(state.position, state.min, state.max),
    };
}

export function withMin(state: SetupState, value: number, travel: number): SetupState {
    const min = round(clamp(value, 0, Math.min(state.max - MIN_SPAN_DEG, travel)));
    return keepInside({ ...state, min });
}

export function withMax(state: SetupState, value: number, travel: number): SetupState {
    const max = round(clamp(value, state.min + MIN_SPAN_DEG, travel));
    return keepInside({ ...state, max });
}

export function withRest(state: SetupState, value: number): SetupState {
    return { ...state, rest: round(clamp(value, state.min, state.max)) };
}

export function clampToWindow(target: number, window: JogWindow): number {
    return clamp(target, window.min, window.max);
}

export function jogDurationMs(from: number | null, to: number): number {
    const distance = from === null ? 0 : Math.abs(to - from);
    return Math.max(MIN_JOG_MS, Math.round((distance / SPEED_DEG_PER_S) * 1000));
}

export function withMarks(doc: HardwareDoc, rowId: string, marks: Marks): HardwareDoc {
    if (!(marks.min < marks.max && marks.min <= marks.rest && marks.rest <= marks.max)) {
        throw new Error('Marks must keep min < max and min <= rest <= max');
    }
    const next = structuredClone(doc);
    const row = actuatorNamed(next, rowId);
    row.limit_min = toRad(marks.min);
    row.limit_max = toRad(marks.max);
    row.default = toRad(marks.rest);
    return next;
}

export function withDirection(doc: HardwareDoc, rowId: string, direction: 1 | -1): HardwareDoc {
    const next = structuredClone(doc);
    actuatorNamed(next, rowId).direction = direction;
    return next;
}

export function setupChoices(rows: BoardRow[]): BoardRow[] {
    return rows.filter((row) => row.enabled);
}

export function setupBlockers(doc: HardwareDoc, rowId: string): string[] {
    const row = actuatorNamed(doc, rowId);
    return row.enabled ? [] : [`${rowId} is disabled: enable it, then build and flash, before moving it`];
}
