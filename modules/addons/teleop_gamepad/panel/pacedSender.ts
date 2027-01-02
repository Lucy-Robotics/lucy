/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

// The node stops the car when the panel is silent for 0.2 s.
export const PUBLISH_PERIOD_MS = 50;
// A stick is never quite still: at most one message per 60 Hz frame reaches the robot.
export const MIN_PERIOD_MS = 16;

/** Sends at once, then on every `changed` and at least every PUBLISH_PERIOD_MS until `stop`. */
export function pacedSender(send: () => void, now: () => number = () => performance.now()) {
    let last = -Infinity;
    let timer: ReturnType<typeof setTimeout>;
    const tick = () => {
        clearTimeout(timer);
        last = now();
        timer = setTimeout(tick, PUBLISH_PERIOD_MS);
        send();
    };
    tick();
    return {
        changed: () => {
            const wait = last + MIN_PERIOD_MS - now();
            if (wait <= 0) return tick();
            clearTimeout(timer);
            timer = setTimeout(tick, wait);
        },
        stop: () => clearTimeout(timer),
    };
}
