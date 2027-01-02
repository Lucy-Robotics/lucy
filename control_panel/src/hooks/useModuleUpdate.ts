/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef, useState } from 'react';
import type { LucydClient } from '../Services/lucyd/client.ts';
import type { ModuleInfo } from '../Services/lucyd/types.ts';
import { followState, followUpdate, runningUpdate, updateModules, type RunningChange } from '../Services/lucyd/updateModules.ts';
import type { ModuleChanges } from '../Utils/modulesCommand.ts';

export interface ModuleUpdate {
    isUpdating: boolean;
    /** The changes being made, null before they start. */
    running: RunningChange | null;
    /** What the failed update printed. */
    problem: string[];
    /** The last update made every change. */
    isDone: boolean;
    update: (changes: ModuleChanges) => Promise<void>;
    stop?: () => void;
}

export function useModuleUpdate(client: LucydClient | null, modules: ModuleInfo[]): ModuleUpdate {
    const [isUpdating, setIsUpdating] = useState(false);
    const [running, setRunning] = useState<RunningChange | null>(null);
    const [problem, setProblem] = useState<string[]>([]);
    const [isDone, setIsDone] = useState(false);
    const isBusy = useRef(false);
    const latestModules = useRef(modules);
    latestModules.current = modules;

    const follow = async (run: (client: LucydClient) => Promise<string[]>) => {
        if (!client || isBusy.current) return;
        isBusy.current = true;
        setIsUpdating(true);
        setIsDone(false);
        setProblem([]);
        try {
            const printed = await run(client);
            setProblem(printed);
            setIsDone(printed.length === 0);
        } catch (error) {
            setProblem([error instanceof Error ? error.message : String(error)]);
        } finally {
            isBusy.current = false;
            setIsUpdating(false);
            setRunning(null);
        }
    };

    // Started before this page was loaded, or by another one.
    const unit = runningUpdate(modules);
    const followed = useRef<string>(undefined);
    useEffect(() => {
        // `modules` may still hold the followed change just after its end.
        if (isUpdating || unit === followed.current) return;
        followed.current = unit;
        if (unit) void follow((lucyd) => followUpdate(lucyd, unit, setRunning).catch(() => followState(unit, () => latestModules.current)));
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [unit, isUpdating]);

    const canStop = client && unit && running?.progress?.steps[0]?.status === 'run';
    const stop = canStop ? () => { client.request({ cmd: 'stop', unit }).catch(() => undefined); } : undefined;

    return { isUpdating, running, problem, isDone, stop, update: (changes) => follow((lucyd) => updateModules(lucyd, changes, setRunning)) };
}
