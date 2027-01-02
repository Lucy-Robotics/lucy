/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { LucydClient } from './client.ts';
import { isReport } from './progress.ts';

const SHOWN_LINES = 5;

export const isRunStart = (line: string): boolean => line.startsWith('lucyd: starting ');

/** lucyd adds its own lines to a unit's log, and keeps the log of the earlier runs above the last `starting`. */
export const printedByLastRun = (logs: string[]): string[] => logs
    .slice(logs.map(isRunStart).lastIndexOf(true) + 1)
    .filter((line) => !line.startsWith('lucyd: '));

/** What the failed unit said last. The units that needed it did not run: their log is the one of an earlier start. */
export async function printedByFailed(client: LucydClient, units: string[]): Promise<string[]> {
    const logs = await Promise.all(units.map(async (unit) => {
        const reply = await client.request({ cmd: 'get', unit });
        return reply.kind === 'unit' && !reply.unit.reason?.startsWith('dependency ')
            ? printedByLastRun(reply.unit.logs).filter((line) => !isReport(line)).slice(-SHOWN_LINES)
            : [];
    }));
    return logs.find((lines) => lines.length > 0) ?? [];
}
