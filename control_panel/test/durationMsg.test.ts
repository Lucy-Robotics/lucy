import { test } from 'node:test';
import assert from 'node:assert/strict';
import { durationMsg } from '../src/Services/ros/handlers/JointState.handler.ts';

test('a goal duration becomes whole seconds and integer nanoseconds under 1e9', () => {
    assert.deepEqual(durationMsg(50), { sec: 0, nanosec: 50_000_000 });
    assert.deepEqual(durationMsg(5814.29), { sec: 5, nanosec: 814_000_000 });
});
