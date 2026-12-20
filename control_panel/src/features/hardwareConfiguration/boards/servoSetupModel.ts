/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { actuatorNamed, type BoardRow, type HardwareDoc } from './boardsModel.ts';

export const TRAVEL_DEG: Record<string, number> = { '180': 180, '270': 270, '300': 300 };
export const INITIAL_REACH_DEG = 30;
export const WIDEN_STEP_DEG = 10;
export const JOG_STEPS_DEG = [1, 5, 10];
export const SPEED_DEG_PER_S = 40;
export const MIN_JOG_MS = 300;

export type MarkName = 'min' | 'max' | 'rest';

export interface Marks {
    min: number;
    max: number;
    rest: number;
}

export interface SetupState {
    reach: number;
    position: number | null;
    marks: Marks;
    marked: MarkName[];
}

export interface JogWindow {
    min: number;
    max: number;
}

const toDeg = (rad: number) => (rad * 180) / Math.PI;
const toRad = (deg: number) => (deg * Math.PI) / 180;
const round = (value: number) => Math.round(value * 100) / 100;

export function travelOf(servoType: string): number {
    return TRAVEL_DEG[servoType] ?? TRAVEL_DEG['180'];
}

export function initialRestDeg(doc: HardwareDoc, rowId: string): number {
    const row = actuatorNamed(doc, rowId);
    const travel = travelOf(String(row.servo_type ?? '180'));
    const rest = typeof row.default === 'number' ? toDeg(row.default) : travel / 2;
    return round(Math.min(Math.max(rest, 0), travel));
}

export function startSetup(doc: HardwareDoc, rowId: string): SetupState {
    const row = actuatorNamed(doc, rowId);
    return {
        reach: INITIAL_REACH_DEG,
        position: null,
        marks: { min: 0, max: travelOf(String(row.servo_type ?? '180')), rest: initialRestDeg(doc, rowId) },
        marked: [],
    };
}

export function jogWindow(rest: number, reach: number, travel: number): JogWindow {
    return { min: Math.max(0, rest - reach), max: Math.min(travel, rest + reach) };
}

export function clampToWindow(target: number, window: JogWindow): number {
    return Math.min(Math.max(target, window.min), window.max);
}

export function widenReach(reach: number, travel: number, by = WIDEN_STEP_DEG): number {
    if (by <= 0) throw new Error('Widening must be positive');
    return Math.min(reach + by, travel);
}

export function jogDurationMs(from: number | null, to: number): number {
    const distance = from === null ? 0 : Math.abs(to - from);
    return Math.max(MIN_JOG_MS, Math.round((distance / SPEED_DEG_PER_S) * 1000));
}

export function markPosition(state: SetupState, which: MarkName): SetupState {
    if (state.position === null) throw new Error('Move the servo before marking a position');
    const marks = { ...state.marks, [which]: round(state.position) };
    if (!(marks.min <= marks.rest && marks.rest <= marks.max)) {
        throw new Error('Marks must keep min <= rest <= max');
    }
    return { ...state, marks, marked: state.marked.includes(which) ? state.marked : [...state.marked, which] };
}

export function marksComplete(state: SetupState): boolean {
    return state.marked.length === 3;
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
