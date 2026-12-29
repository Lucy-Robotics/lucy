/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import type { LucydClient } from '../Services/lucyd/client.ts';
import { updateModules } from '../Services/lucyd/updateModules.ts';
import type { ModuleChanges } from '../Utils/modulesCommand.ts';

export interface ModuleUpdate {
    isUpdating: boolean;
    /** What the change that failed printed. */
    problem: string[];
    /** The last update made every change. */
    isDone: boolean;
    update: (changes: ModuleChanges) => Promise<void>;
}

export function useModuleUpdate(client: LucydClient | null): ModuleUpdate {
    const [isUpdating, setIsUpdating] = useState(false);
    const [problem, setProblem] = useState<string[]>([]);
    const [isDone, setIsDone] = useState(false);

    const update = async (changes: ModuleChanges) => {
        if (!client || isUpdating) return;
        setIsUpdating(true);
        setIsDone(false);
        setProblem([]);
        try {
            const printed = await updateModules(client, changes);
            setProblem(printed);
            setIsDone(printed.length === 0);
        } catch (error) {
            setProblem([error instanceof Error ? error.message : String(error)]);
        } finally {
            setIsUpdating(false);
        }
    };

    return { isUpdating, problem, isDone, update };
}
