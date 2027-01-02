/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useSyncExternalStore } from 'react';

export type GamepadSource = 'car' | 'browser';

const STORAGE_KEY = 'gamepadSource';
const listeners = new Set<() => void>();
let taken: GamepadSource | null = null;

export function chosenSource(): GamepadSource | null {
    const stored = localStorage.getItem(STORAGE_KEY);
    return stored === 'car' || stored === 'browser' ? stored : null;
}

export function chooseSource(source: GamepadSource) {
    localStorage.setItem(STORAGE_KEY, source);
    listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
    listeners.add(listener);
    window.addEventListener('storage', listener);
    return () => {
        listeners.delete(listener);
        window.removeEventListener('storage', listener);
    };
}

export const useChosenSource = () => useSyncExternalStore(subscribe, chosenSource);

export function drivingSource(connected: Record<GamepadSource, boolean | null>): GamepadSource {
    const chosen = chosenSource();
    if (chosen) return chosen;
    const isGone = !taken || connected[taken] === false;
    if (isGone && (connected.car || connected.browser)) taken = connected.browser ? 'browser' : 'car';
    return taken ?? 'car';
}
