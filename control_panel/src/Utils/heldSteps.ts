/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const SINGLE_PRESS_S = 0.4;
const SPEED_UP_S = 6;
const FIRST_STEPS_PER_S = 10;
const MAX_STEPS_PER_S = 400;

/** How many steps an arrow key has made after this time held: one for a press, a slow steady pace, then faster only when it stays held, up to 400 per second (40° for steps of 0.1°). */
export function heldSteps(heldMs: number): number {
    const time = Math.max(0, heldMs / 1000 - SINGLE_PRESS_S);
    const speedingUp = Math.min(time, SPEED_UP_S);
    const gained = MAX_STEPS_PER_S - FIRST_STEPS_PER_S;
    return 1 + Math.floor(FIRST_STEPS_PER_S * time + gained * (speedingUp ** 4 / (4 * SPEED_UP_S ** 3) + time - speedingUp));
}
