/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ModuleChanges } from '../../Utils/modulesCommand.ts';
import type { LucydClient } from './client.ts';
import { printedByFailed, printedByLastRun } from './failure.ts';
import { isLive } from './launch.ts';
import { lastReport, type UpdateProgress } from './progress.ts';
import type { ModuleInfo } from './types.ts';

const POLL_MS = 1000;
const UPDATE_UNIT = /^lucy\.(add|remove)@(.+)$/;

export interface RunningChange {
    action: 'add' | 'remove';
    id: string;
    /** Null until the command says what it does. */
    progress: UpdateProgress | null;
}

type Show = (change: RunningChange) => void;

/** The module change lucyd runs now, whoever started it. */
export const runningUpdate = (modules: ModuleInfo[]): string | undefined => modules
    .flatMap(({ units }) => units)
    .find((unit) => UPDATE_UNIT.test(unit.name) && isLive(unit))?.name;

/**
 * Shows a started change until it ends, and gives what it printed when it failed.
 * Asked again and again: a new addon restarts the panel, and the events sent meanwhile are lost.
 */
export async function followUpdate(client: LucydClient, unit: string, show: Show, pollMs = POLL_MS): Promise<string[]> {
    const [, action, id] = UPDATE_UNIT.exec(unit) as unknown as [string, RunningChange['action'], string];
    let progress: UpdateProgress | null = null;
    show({ action, id, progress });
    for (;;) {
        await new Promise((resolve) => setTimeout(resolve, pollMs));
        const reply = await client.request({ cmd: 'get', unit }).catch((error: unknown) => {
            if (client.getStatus() === 'connected') throw error;
            return null;
        });
        if (reply?.kind !== 'unit') continue;
        progress = lastReport(printedByLastRun(reply.unit.logs)) ?? progress;
        show({ action, id, progress });
        const { summary } = reply.unit;
        if (isLive(summary)) continue;
        if (summary.state !== 'failed') return [];
        const step = progress?.steps.find(({ status }) => status === 'fail');
        const reason = step && progress?.errors.length ? progress.errors : await printedByFailed(client, [unit]);
        return [step ? `${step.label} failed` : `lucy ${action} ${id} failed`, ...reason];
    }
}

/**
 * Runs `lucy remove`, then `lucy add`, and gives what the first failed one printed: nothing when all went well.
 * shortcut: one module per command, one at a time, until lucyd takes several modules in one start.
 */
export async function updateModules(client: LucydClient, { add, remove }: ModuleChanges, show: Show, pollMs = POLL_MS): Promise<string[]> {
    for (const [action, ids] of [['remove', remove], ['add', add]] as const) {
        for (const id of ids) {
            const unit = `lucy.${action}@${id}`;
            await client.request({ cmd: 'start', unit, args: [id] });
            const problem = await followUpdate(client, unit, show, pollMs);
            if (problem.length > 0) return problem;
        }
    }
    return [];
}
