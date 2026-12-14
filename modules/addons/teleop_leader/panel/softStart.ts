/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/** Normal following: each leader pose is a goal this far ahead. */
export const FOLLOW_STEP_MS = 50;
/** Slow approach until then, faster up to the servo's top speed by `FULL_SPEED_MS`, then at top speed until there. */
export const GENTLE_UNTIL_MS = 3000;
export const FULL_SPEED_MS = 5000;
const GENTLE_RAD_PER_S = 0.5;
const TOP_RAD_PER_S = 5;
/** The follower is on the leader's pose: the soft start is over. */
export const REACHED_RAD = 0.05;

/** Largest gap, in radians, between the leader's pose and the follower's measured one. */
export function poseGap(leader: Record<string, number>, follower: Record<string, number | undefined>): number {
    let gap = 0;
    for (const [name, target] of Object.entries(leader)) {
        const actual = follower[name];
        if (actual !== undefined) gap = Math.max(gap, Math.abs(target - actual));
    }
    return gap;
}

/** How far ahead to set the goal, `elapsedMs` into the soft start with the follower `gapRad` away. */
export function softStartStepMs(elapsedMs: number, gapRad: number): number {
    if (gapRad < REACHED_RAD) return FOLLOW_STEP_MS;
    // Never drop the cap at 5 s: the rest of the gap in one 50 ms step is a jolt.
    const ramp = Math.min(1, Math.max(0, (elapsedMs - GENTLE_UNTIL_MS) / (FULL_SPEED_MS - GENTLE_UNTIL_MS)));
    const speed = GENTLE_RAD_PER_S + ramp * (TOP_RAD_PER_S - GENTLE_RAD_PER_S);
    return Math.max(FOLLOW_STEP_MS, (gapRad / speed) * 1000);
}
