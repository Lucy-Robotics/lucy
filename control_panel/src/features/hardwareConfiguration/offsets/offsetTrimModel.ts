/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export const MAX_CORRECTION_RAD = Math.PI / 12;

type Row = Record<string, unknown>;

export type Corrections = Record<string, number>;

export interface TrimmableActuator {
    id: string;
    joint: string;
}

export interface TrimmedActuator {
    id: string;
    joint: string;
    offsetBefore: number;
    offsetAfter: number;
}

export interface TrimResult {
    doc: Row;
    trimmed: TrimmedActuator[];
}

const isRow = (value: unknown): value is Row =>
    Boolean(value) && typeof value === 'object' && !Array.isArray(value);

const finiteOr = (value: unknown, fallback: number): number => {
    const n = Number(value);
    return Number.isFinite(n) ? n : fallback;
};

const nonZeroOr = (value: unknown, fallback: number): number => {
    const n = Number(value);
    return Number.isFinite(n) && n !== 0 ? n : fallback;
};

const jointOf = (row: Row): string => String(row.urdf_joint ?? '').trim();

const isTrimmable = (row: unknown): row is Row =>
    isRow(row) && row.enabled !== false && jointOf(row) !== '' && Number.isFinite(Number(row.offset));

export function clampCorrection(correctionRad: number): number {
    return Math.min(MAX_CORRECTION_RAD, Math.max(-MAX_CORRECTION_RAD, correctionRad));
}

export function offsetDeltaFor(correctionRad: number, direction: number, scale: number): number {
    return -correctionRad / (direction * scale);
}

export function trimmableActuators(doc: Row | null): TrimmableActuator[] {
    const actuators = doc && Array.isArray(doc.actuators) ? doc.actuators : [];
    return actuators.filter(isTrimmable).map((row) => ({
        id: String(row.id ?? jointOf(row)),
        joint: jointOf(row),
    }));
}

export function pendingCorrections(corrections: Corrections): Corrections {
    return Object.fromEntries(Object.entries(corrections).filter(([, rad]) => rad !== 0));
}

function trimRow(row: Row, correctionRad: number, runningOffset: number): Row {
    const savedOffset = finiteOr(row.offset, 0);
    const offset = runningOffset + offsetDeltaFor(
        clampCorrection(correctionRad),
        nonZeroOr(row.direction, 1),
        nonZeroOr(row.scale, 1),
    );
    const defaultBefore = finiteOr(row.default, savedOffset);
    const low = finiteOr(row.limit_min, -Infinity);
    const high = finiteOr(row.limit_max, Infinity);
    return {
        ...row,
        offset,
        default: Math.min(high, Math.max(low, defaultBefore + offset - savedOffset)),
    };
}

const ROUNDING_RAD = 1e-6;

/** A failed APPLY leaves at most one correction between them: a larger gap is another calibration. */
function sameCalibration(row: Row, runningOffset: number): boolean {
    const largestTrim = MAX_CORRECTION_RAD / Math.abs(nonZeroOr(row.scale, 1));
    return Math.abs(Number(row.offset) - runningOffset) <= largestTrim + ROUNDING_RAD;
}

/** A correction is relative to the offset the joint runs with, which the preset may no longer hold. */
export function trimJointOffsets(
    doc: Row,
    corrections: Corrections,
    runningOffsets: Map<string, number>,
): TrimResult {
    const actuators = Array.isArray(doc.actuators) ? doc.actuators.slice() : [];
    const trimmed: TrimmedActuator[] = [];
    actuators.forEach((row, index) => {
        if (!isTrimmable(row) || !(jointOf(row) in corrections)) return;
        const offsetBefore = runningOffsets.get(jointOf(row));
        if (offsetBefore === undefined) {
            throw new Error(`The running controllers give no offset for ${jointOf(row)}.`);
        }
        if (!sameCalibration(row, offsetBefore)) {
            throw new Error(
                `The controllers run ${jointOf(row)} with another calibration than the preset: activate the preset again first.`,
            );
        }
        if (corrections[jointOf(row)] === 0 && row.offset === offsetBefore) return;
        const next = trimRow(row, corrections[jointOf(row)], offsetBefore);
        actuators[index] = next;
        trimmed.push({
            id: String(row.id ?? jointOf(row)),
            joint: jointOf(row),
            offsetBefore,
            offsetAfter: Number(next.offset),
        });
    });
    const missing = Object.keys(pendingCorrections(corrections)).filter((joint) => !trimmed.some((t) => t.joint === joint));
    if (missing.length > 0) {
        throw new Error(`No calibrated actuator drives ${missing.join(', ')}.`);
    }
    return { doc: { ...doc, actuators }, trimmed };
}

export function previewAngles(angles: Map<string, number>, corrections: Corrections): Map<string, number> {
    const wanted = Object.entries(pendingCorrections(corrections)).filter(([joint]) => angles.has(joint));
    if (wanted.length === 0) return angles;
    const next = new Map(angles);
    for (const [joint, rad] of wanted) next.set(joint, (angles.get(joint) as number) + rad);
    return next;
}
