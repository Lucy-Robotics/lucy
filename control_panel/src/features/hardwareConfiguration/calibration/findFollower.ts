/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { CalibrationStatus } from './calibrationModel.ts';

export type FindStep =
    | { step: 'unplug' }
    | { step: 'replug'; serial: string }
    | { step: 'too_many' };

export function pluggedSerials(status: CalibrationStatus): string[] {
    return [...new Set(status.adapters.map((a) => a.serial).filter((s): s is string => !!s))];
}

export function nextFindStep(before: string[], current: FindStep, now: string[]): FindStep {
    if (current.step === 'replug') return current;
    const gone = before.filter((serial) => !now.includes(serial));
    if (gone.length === 1) return { step: 'replug', serial: gone[0] };
    if (gone.length > 1) return { step: 'too_many' };
    return { step: 'unplug' };
}
