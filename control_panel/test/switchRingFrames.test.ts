/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { outlineAngle, switchRingFrames } from '../src/Utils/switchRingFrames.ts';

const degrees = ({ transform }: { transform: string }) => Number(/rotate\((.*)deg\)/.exec(transform)![1]);

test('a turn of the outline passes the middle of each side in order', () => {
    const near = (actual: number, expected: number) => assert.ok(Math.abs(actual - expected) < 1e-6, `${actual} is not ${expected}`);
    [0, 0.25, 0.5, 0.75, 1, 1.25].forEach((turns) => near(outlineAngle(turns, 100, 34), turns * 360));
});

test('the arc always moves forward, never covers more than half, and loops without a jump', () => {
    const { tail, head } = switchRingFrames(100, 34);
    const tails = tail.map(degrees);
    const arcs = head.map((frame) => degrees(frame) + 180);
    const heads = tails.map((angle, i) => angle + arcs[i]);
    assert.ok(arcs.every((arc) => arc > 0 && arc <= 180));
    for (const angles of [tails, heads]) assert.ok(angles.every((angle, i) => i === 0 || angle > angles[i - 1]));
    assert.ok(Math.max(...arcs) > 3 * Math.min(...arcs), 'it stretches and shrinks');
    assert.ok(Math.abs(tails.at(-1)! - tails[0] - 360) < 1e-6);
    assert.ok(Math.abs(arcs.at(-1)! - arcs[0]) < 1e-6);
});
