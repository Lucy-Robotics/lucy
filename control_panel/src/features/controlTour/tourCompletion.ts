/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const TOUR_COMPLETED_KEY = 'gettingStartedCompleted';
export const TOUR_REPLAY_EVENT = 'replayControlTour';

export const isTourCompleted = () => localStorage.getItem(TOUR_COMPLETED_KEY) === 'true';

export const completeTour = () => localStorage.setItem(TOUR_COMPLETED_KEY, 'true');

export function replayTour() {
    localStorage.removeItem(TOUR_COMPLETED_KEY);
    window.dispatchEvent(new Event(TOUR_REPLAY_EVENT));
}
