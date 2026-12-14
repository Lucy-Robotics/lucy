import { test } from 'node:test';
import assert from 'node:assert/strict';
import { FOLLOW_STEP_MS, poseGap, softStartStepMs } from '../softStart.ts';

test('the gap is the largest joint error, ignoring joints without feedback', () => {
    assert.equal(poseGap({ a: 1, b: -1, c: 3 }, { a: 0.5, b: 0, c: undefined }), 1);
});

test('the soft start is slow, speeds up from 3 s, and stays at top speed after 5 s', () => {
    assert.equal(softStartStepMs(1000, 1), 2000); // 1 rad at 0.5 rad/s
    assert.equal(softStartStepMs(4000, 1), 1000 / 2.75); // halfway up the ramp
    assert.equal(softStartStepMs(9000, 1), 200); // 1 rad at 5 rad/s, not in one 50 ms step
    assert.equal(softStartStepMs(9000, 0.2), FOLLOW_STEP_MS);
});

test('once the follower is on the leader, it follows normally at once', () => {
    assert.equal(softStartStepMs(500, 0.01), FOLLOW_STEP_MS);
});
