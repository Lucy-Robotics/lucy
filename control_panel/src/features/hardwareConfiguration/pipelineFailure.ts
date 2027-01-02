/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { readableError } from './calibration/calibrationModel.ts';

export function formatPipelineFailure(res: {
    message?: string;
    errors?: string[];
    boards_flashed?: string[];
}): string {
    const bits: string[] = [];
    const push = (raw: string) => {
        const t = readableError(raw);
        if (!t) return;
        bits.push(t);
    };
    if (res.message) push(res.message);
    for (const e of res.errors ?? []) push(e);
    const unique: string[] = [];
    for (const b of bits) {
        if (!unique.includes(b)) unique.push(b);
    }
    const failure = unique.join('\n') || 'Configure pipeline failed';
    const flashed = res.boards_flashed ?? [];
    return flashed.length > 0 ? `${failure}\nConfirmed flashed: ${flashed.join(', ')}` : failure;
}
