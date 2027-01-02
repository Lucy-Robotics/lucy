/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/** Share of the outline the arc covers at its shortest, and what it gains at its longest (at most half in all). */
const SHORTEST = 0.06;
const GROWTH = 0.42;
const SAMPLES = 120;

const easeInOut = (t: number) => (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);

/** Angle in degrees, clockwise from the top, of the point at `turns` of the outline of a box, from its top centre. */
export function outlineAngle(turns: number, width: number, height: number): number {
    const whole = Math.floor(turns);
    const along = (turns - whole) * 2 * (width + height);
    const [x, y] = along < width / 2 ? [along, -height / 2]
        : along < width / 2 + height ? [width / 2, along - width / 2 - height / 2]
            : along < 1.5 * width + height ? [width + height - along, height / 2]
                : along < 1.5 * width + 2 * height ? [-width / 2, 1.5 * width + 1.5 * height - along]
                    : [along - 2 * width - 2 * height, -height / 2];
    const degrees = Math.atan2(x, -y) * 180 / Math.PI;
    return whole * 360 + (degrees < 0 ? degrees + 360 : degrees);
}

/**
 * One loop of an arc that runs around a box, stretches, then shrinks into its head.
 * The arc is where two turning halves overlap, `head` being nested in `tail`: transforms alone,
 * so the browser keeps it moving while the page is busy loading a robot.
 */
export function switchRingFrames(width: number, height: number) {
    const frames = Array.from({ length: SAMPLES + 1 }, (_, i) => {
        const t = i / SAMPLES;
        const drift = (1 - GROWTH) * t;
        const tail = outlineAngle(drift + GROWTH * easeInOut(Math.max(0, 2 * t - 1)), width, height);
        const head = outlineAngle(SHORTEST + drift + GROWTH * easeInOut(Math.min(1, 2 * t)), width, height);
        return { tail, head };
    });
    return {
        tail: frames.map(({ tail }) => ({ transform: `rotate(${tail}deg)` })),
        head: frames.map(({ tail, head }) => ({ transform: `rotate(${head - tail - 180}deg)` })),
    };
}
