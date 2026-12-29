/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ModuleChanges } from '../../Utils/modulesCommand.ts';
import type { LucydClient } from './client.ts';
import { printedByFailed } from './failure.ts';
import { isLive } from './launch.ts';

const POLL_MS = 1000;

/** Asked again and again: a new addon restarts the panel, and the events sent meanwhile are lost. */
async function hasFailed(client: LucydClient, unit: string, pollMs: number): Promise<boolean> {
    for (;;) {
        await new Promise((resolve) => setTimeout(resolve, pollMs));
        const reply = await client.request({ cmd: 'get', unit }).catch((error: unknown) => {
            if (client.getStatus() === 'connected') throw error;
            return null;
        });
        if (reply?.kind === 'unit' && !isLive(reply.unit.summary)) return reply.unit.summary.state === 'failed';
    }
}

/**
 * Runs `lucy remove`, then `lucy add`, and gives what the first failed one printed: nothing when all went well.
 * shortcut: one module per command, one at a time, until lucyd takes several modules in one start.
 */
export async function updateModules(client: LucydClient, { add, remove }: ModuleChanges, pollMs = POLL_MS): Promise<string[]> {
    for (const [action, ids] of [['remove', remove], ['add', add]] as const) {
        for (const id of ids) {
            const unit = `lucy.${action}@${id}`;
            await client.request({ cmd: 'start', unit, args: [id] });
            if (!await hasFailed(client, unit, pollMs)) continue;
            const printed = await printedByFailed(client, [unit]);
            return printed.length > 0 ? printed : [`lucy ${action} ${id} failed`];
        }
    }
    return [];
}
