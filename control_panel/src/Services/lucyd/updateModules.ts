/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { modulesCommand, type ModuleChanges } from '../../Utils/modulesCommand.ts';
import type { LucydClient } from './client.ts';
import { isRunStart, printedByFailed, printedByLastRun } from './failure.ts';
import { allUnits, isLive } from './launch.ts';
import { lastReport, type UpdateProgress } from './progress.ts';
import type { ModuleInfo } from './types.ts';

const POLL_MS = 1000;
const CHANGE_UNIT = 'lucy.change@';

export interface RunningChange extends ModuleChanges {
    /** Null until the command says what it does. */
    progress: UpdateProgress | null;
}

/** `random+-poses` adds `random` and removes `poses`. */
const changesOf = (unit: string): ModuleChanges => {
    const words = unit.slice(CHANGE_UNIT.length).split('+');
    return {
        add: words.filter((word) => !word.startsWith('-')),
        remove: words.filter((word) => word.startsWith('-')).map((word) => word.slice(1)),
    };
};

const failure = (unit: string): string => `${modulesCommand(changesOf(unit)).join(', ')} failed`;

export const canChangeModules = (modules: ModuleInfo[]): boolean => allUnits(modules).some(({ name }) => name === CHANGE_UNIT);

/** The module change lucyd runs now, whoever started it. */
export const runningUpdate = (modules: ModuleInfo[]): string | undefined => allUnits(modules)
    .find((unit) => unit.name.startsWith(CHANGE_UNIT) && isLive(unit))?.name;

/**
 * Shows a started change until it ends, and gives what it printed when it failed.
 * Asked again and again: a new addon restarts the panel, and the events sent meanwhile are lost.
 */
export async function followUpdate(client: LucydClient, unit: string, show: (change: RunningChange) => void, pollMs = POLL_MS): Promise<string[]> {
    const changes = changesOf(unit);
    let progress: UpdateProgress | null = null;
    show({ ...changes, progress });
    for (;;) {
        await new Promise((resolve) => setTimeout(resolve, pollMs));
        const reply = await client.request({ cmd: 'get', unit }).catch((error: unknown) => {
            if (client.getStatus() === 'connected') throw error;
            return null;
        });
        if (reply?.kind !== 'unit') continue;
        const { summary, logs } = reply.unit;
        // lucyd gives only the end of a log. Once the start of the run has left it, so may have its last report.
        progress = lastReport(printedByLastRun(logs)) ?? (logs.some(isRunStart) ? null : progress);
        show({ ...changes, progress });
        if (isLive(summary)) continue;
        if (summary.state !== 'failed') return [];
        const step = progress?.steps.find(({ status }) => status === 'fail');
        const reason = step && progress?.errors.length ? progress.errors : await printedByFailed(client, [unit]);
        return [step ? `${step.label} failed` : failure(unit), ...reason];
    }
}

/** For a visitor of the public website, whom lucyd refuses `get`: only the state of the change is known. */
export async function followState(unit: string, modules: () => ModuleInfo[], pollMs = POLL_MS): Promise<string[]> {
    for (;;) {
        const listed = allUnits(modules()).find(({ name }) => name === unit);
        if (!listed || !isLive(listed)) return listed?.state === 'failed' ? [failure(unit)] : [];
        await new Promise((resolve) => setTimeout(resolve, pollMs));
    }
}

/** One command for all the changes: a new addon reloads the page, which would forget a list of its own. */
export async function updateModules(client: LucydClient, { add, remove }: ModuleChanges, show: (change: RunningChange) => void, pollMs = POLL_MS): Promise<string[]> {
    const modules = [...add, ...remove.map((id) => `-${id}`)].join('+');
    const unit = CHANGE_UNIT + modules;
    await client.request({ cmd: 'start', unit, args: [modules] });
    return followUpdate(client, unit, show, pollMs);
}
