/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/** Normal following: each leader pose is a goal this far ahead. */
export const FOLLOW_STEP_MS = 50;
/** Slow approach until then, faster after, and on the leader by `FULL_SPEED_MS`: no speed cap from there. */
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
    if (elapsedMs >= FULL_SPEED_MS || gapRad < REACHED_RAD) return FOLLOW_STEP_MS;
    const ramp = Math.max(0, (elapsedMs - GENTLE_UNTIL_MS) / (FULL_SPEED_MS - GENTLE_UNTIL_MS));
    const speed = GENTLE_RAD_PER_S + ramp * (TOP_RAD_PER_S - GENTLE_RAD_PER_S);
    // Arrive by 5 s at the latest, so the normal following starts on the leader, without a jolt.
    return Math.max(FOLLOW_STEP_MS, Math.min((gapRad / speed) * 1000, FULL_SPEED_MS - elapsedMs));
}
