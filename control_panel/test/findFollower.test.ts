import { test } from 'node:test';
import assert from 'node:assert/strict';
import { nextFindStep } from '../src/features/hardwareConfiguration/calibration/findFollower.ts';

test('the one adapter that disappears is the follower', () => {
    assert.deepEqual(nextFindStep(['A', 'B'], { step: 'unplug' }, ['B']), { step: 'replug', serial: 'A' });
});

test('nothing unplugged yet keeps asking', () => {
    assert.deepEqual(nextFindStep(['A', 'B'], { step: 'unplug' }, ['A', 'B']), { step: 'unplug' });
});

test('two arms unplugged at once cannot tell the follower', () => {
    assert.deepEqual(nextFindStep(['A', 'B'], { step: 'unplug' }, []), { step: 'too_many' });
});

test('once found the follower stays found until it is plugged back', () => {
    assert.deepEqual(nextFindStep(['A', 'B'], { step: 'replug', serial: 'A' }, ['B']), { step: 'replug', serial: 'A' });
});
