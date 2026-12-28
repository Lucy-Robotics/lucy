/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { LucydClient } from './client.ts';

const SHOWN_LINES = 5;
/** lucyd adds its own lines to a unit's log, and keeps the log of the earlier runs above the last `starting`. */
const printedByLastRun = (logs: string[]): string[] => logs
    .slice(logs.map((line) => line.startsWith('lucyd: starting ')).lastIndexOf(true) + 1)
    .filter((line) => !line.startsWith('lucyd: '))
    .slice(-SHOWN_LINES);

/** What the first failed unit that printed something said last: the units that needed it fail without a word. */
export async function printedByFailed(client: LucydClient, units: string[]): Promise<string[]> {
    const logs = await Promise.all(units.map(async (unit) => {
        const reply = await client.request({ cmd: 'get', unit });
        return reply.kind === 'unit' ? printedByLastRun(reply.unit.logs) : [];
    }));
    return logs.find((lines) => lines.length > 0) ?? [];
}
