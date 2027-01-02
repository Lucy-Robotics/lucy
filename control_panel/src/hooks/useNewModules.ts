/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';

const STORAGE_KEY = 'lucy_seen_modules';

function readSeen(): string[] | null {
    try {
        const seen: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null');
        return Array.isArray(seen) ? seen : null;
    } catch {
        return null;
    }
}

/** The installed modules that were there on the last visit or are used now: all of them on a first visit. */
const stillSeen = (seen: string[] | null, installed: string[], used: string[]): string[] =>
    installed.filter((id) => !seen || seen.includes(id) || used.includes(id));

/** The modules installed since this browser last saw the list, until they are looked at or used. */
export function useNewModules(installed: string[], used: string[]) {
    const [seen, setSeen] = useState(readSeen);
    // Empty until lucyd answers.
    const next = installed.length > 0 ? stillSeen(seen, installed, used) : seen;
    if (String(next) !== String(seen)) setSeen(next);

    useEffect(() => {
        if (!seen) return;
        try {
            localStorage.setItem(STORAGE_KEY, JSON.stringify(seen));
        } catch {
            // the dots still go away in this tab
        }
    }, [seen]);

    return {
        newModules: next ? installed.filter((id) => !next.includes(id)) : [],
        markSeen: (id: string) => setSeen((current) => [...(current ?? []), id]),
    };
}
