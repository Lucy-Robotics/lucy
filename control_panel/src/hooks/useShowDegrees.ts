/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useSyncExternalStore } from 'react';

const SHOW_DEGREES_SETTING = 'showDegreesEnabled';
const CHANGED_EVENT = 'showDegreesChanged';

const isShowDegreesEnabled = () => localStorage.getItem(SHOW_DEGREES_SETTING) !== 'false';

const subscribe = (listener: () => void) => {
    window.addEventListener(CHANGED_EVENT, listener);
    return () => window.removeEventListener(CHANGED_EVENT, listener);
};

export function setShowDegrees(next: boolean): void {
    localStorage.setItem(SHOW_DEGREES_SETTING, String(next));
    window.dispatchEvent(new Event(CHANGED_EVENT));
}

export const useShowDegrees = (): boolean => useSyncExternalStore(subscribe, isShowDegreesEnabled);
