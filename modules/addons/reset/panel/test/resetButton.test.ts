import '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import reset from '../index.tsx';

const page = (isSending: boolean, poses: Record<string, number>[] = []) => ({
    isSending,
    joints: [{ name: 'a', currentValue: 1, restValue: 0.5 }, { name: 'b', currentValue: 1 }] as never,
    loadPose: (joints: Record<string, number>) => { poses.push(joints); },
    publishPose: () => {},
    moveJointFraction: () => {},
});

test('RESET brings every joint back to rest, 0 when the robot gives none', () => {
    const poses: Record<string, number>[] = [];
    reset.useWindow(page(true, poses)).railItem.onClick();
    assert.deepEqual(poses, [{ a: 0.5, b: 0 }]);
});

test('RESET is disabled while Control Robot is OFF, and locked while a module drives the robot', () => {
    const { railItem, movesJoints } = reset.useWindow(page(false));
    assert.equal(railItem.disabled, true);
    assert.equal(movesJoints, true);
});
