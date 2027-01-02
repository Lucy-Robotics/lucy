/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useSyncExternalStore } from 'react';

const TOUR_COMPLETED_KEY = 'gettingStartedCompleted';
export const TOUR_REPLAY_EVENT = 'replayControlTour';
const TOUR_COMPLETED_EVENT = 'controlTourCompleted';

export const isTourCompleted = () => localStorage.getItem(TOUR_COMPLETED_KEY) === 'true';

export function completeTour() {
    localStorage.setItem(TOUR_COMPLETED_KEY, 'true');
    window.dispatchEvent(new Event(TOUR_COMPLETED_EVENT));
}

export function replayTour() {
    localStorage.removeItem(TOUR_COMPLETED_KEY);
    window.dispatchEvent(new Event(TOUR_REPLAY_EVENT));
}

function subscribe(listener: () => void) {
    window.addEventListener(TOUR_COMPLETED_EVENT, listener);
    window.addEventListener(TOUR_REPLAY_EVENT, listener);
    return () => {
        window.removeEventListener(TOUR_COMPLETED_EVENT, listener);
        window.removeEventListener(TOUR_REPLAY_EVENT, listener);
    };
}

export const useIsTourCompleted = () => useSyncExternalStore(subscribe, isTourCompleted);
