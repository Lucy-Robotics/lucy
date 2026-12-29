/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export interface UpdateStep {
    label: string;
    status: 'run' | 'ok' | 'fail' | 'cancel';
    /** From 0 to 1, null while the command does not tell. */
    fraction: number | null;
    /** What the fraction counts, e.g. `42/87`. */
    count: string;
    /** The last lines the running step printed. */
    lines: string[];
}

export interface UpdateProgress {
    total: number;
    steps: UpdateStep[];
    /** The lines of the failed step that tell an error. */
    errors: string[];
}

/** installer/progress.py writes it before each report. */
const PREFIX = 'progress: ';

export const isReport = (line: string): boolean => line.startsWith(PREFIX);

export function lastReport(printed: string[]): UpdateProgress | null {
    const report = printed.filter(isReport).pop();
    return report ? JSON.parse(report.slice(PREFIX.length)) as UpdateProgress : null;
}
