import { test } from 'node:test';
import assert from 'node:assert/strict';
import { FOLLOW_STEP_MS, poseGap, softStartStepMs } from '../softStart.ts';

test('the gap is the largest joint error, ignoring joints without feedback', () => {
    assert.equal(poseGap({ a: 1, b: -1, c: 3 }, { a: 0.5, b: 0, c: undefined }), 1);
});

test('the soft start is slow, its cap rises from 3 s, and goes at 5 s', () => {
    assert.equal(softStartStepMs(1000, 1), 2000); // 1 rad at 0.5 rad/s
    assert.ok(Math.abs(softStartStepMs(4000, 1) - 1000 / 5.25) < 1e-9); // halfway up the ramp
    assert.equal(softStartStepMs(5000, 1), FOLLOW_STEP_MS);
});

test('once the follower is on the leader, it follows normally at once', () => {
    assert.equal(softStartStepMs(500, 0.01), FOLLOW_STEP_MS);
});
