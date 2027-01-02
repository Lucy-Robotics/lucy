/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { heldSteps } from '../src/Utils/heldSteps.ts';

test('a held arrow key starts with one step, keeps a slow pace, speeds up when it stays held, and has a top speed', () => {
    assert.equal(heldSteps(0), 1);
    assert.equal(heldSteps(400), 1, 'a press is one step, even a slow one');
    const perSecond = Array.from({ length: 9 }, (_, second) => heldSteps((second + 1) * 1000) - heldSteps(second * 1000));
    assert.ok(perSecond.every((steps, i) => i === 0 || steps >= perSecond[i - 1]!), `never slower: ${perSecond}`);
    assert.ok(heldSteps(1400) <= 12, 'about 1° in the first second');
    assert.ok(perSecond.slice(7).every((steps) => Math.abs(steps - 400) <= 1), `40° per second with steps of 0.1°: ${perSecond}`);
});
