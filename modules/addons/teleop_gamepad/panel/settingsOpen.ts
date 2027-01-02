/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useSyncExternalStore } from 'react';

let open = false;
const listeners = new Set<() => void>();

function setOpen(next: boolean) {
    open = next;
    listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
    listeners.add(listener);
    return () => { listeners.delete(listener); };
}

/** The settings are over the control page: a button pressed to bind it must not drive the car. */
export const useDrivePaused = () => useSyncExternalStore(subscribe, () => open);

export function usePauseDrive(paused: boolean) {
    useEffect(() => {
        if (!paused) return;
        setOpen(true);
        return () => setOpen(false);
    }, [paused]);
}
