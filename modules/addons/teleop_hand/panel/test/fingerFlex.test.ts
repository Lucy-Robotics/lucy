import { test } from 'node:test';
import assert from 'node:assert/strict';
import { FINGER_JOINT_LIMITS, fingerFlex, fingerJointAngles, THUMB_JOINT_LIMITS, weightedFlex } from '../fingerFlex.ts';
import { toPixelSpace } from '../geometry.ts';

const straightFinger = {
    tip: { x: 0, y: -4, z: 0 },
    dip: { x: 0, y: -3, z: 0 },
    pip: { x: 0, y: -2, z: 0 },
    mcp: { x: 0, y: -1, z: 0 },
    wrist: { x: 0, y: 0, z: 0 },
};

test('a straight finger reads 0 rad on every joint and 0 flex', () => {
    assert.deepEqual(fingerJointAngles(straightFinger).map((a) => Math.round(a * 1e9) / 1e9), [0, 0, 0]);
    assert.equal(fingerFlex(straightFinger, FINGER_JOINT_LIMITS), 0);
});

test('a middle joint bent at a right angle reads pi/2 on the PIP only', () => {
    const angles = fingerJointAngles({ ...straightFinger, tip: { x: 2, y: -2, z: 0 }, dip: { x: 1, y: -2, z: 0 } });
    assert.ok(Math.abs(angles[1] - Math.PI / 2) < 1e-9);
    assert.ok(Math.abs(angles[2]) < 1e-9);
});

test('an open hand measured at 0.19 rad on every joint stays below 5 percent flex', () => {
    assert.ok(weightedFlex([0.19, 0.19, 0.19], FINGER_JOINT_LIMITS) < 0.05);
});

test('every joint past its bent limit gives a fully flexed finger', () => {
    assert.equal(weightedFlex([0.65, 1.8, 0.75], FINGER_JOINT_LIMITS), 1);
    assert.equal(weightedFlex([3, 3, 3], FINGER_JOINT_LIMITS), 1);
});

test('the PIP alone fully bent carries half of a finger flex', () => {
    assert.equal(weightedFlex([0, 1.8, 0], FINGER_JOINT_LIMITS), 0.5);
});

test('the thumb ignores its CMC angle', () => {
    assert.equal(weightedFlex([0.8, 0.5, 0], THUMB_JOINT_LIMITS), weightedFlex([0.8, 0.5, 1], THUMB_JOINT_LIMITS));
    assert.equal(weightedFlex([0.8, 0.5, 0], THUMB_JOINT_LIMITS), 1);
});

test('pixel space keeps a right angle square on a wide camera frame', () => {
    const normalized = [{ x: 0.5, y: 0.5, z: 0 }, { x: 0.6, y: 0.5, z: 0 }, { x: 0.6, y: 0.5 - 0.1 * 16 / 9, z: 0 }];
    const [a, b, c] = toPixelSpace(normalized, 1600, 900);
    const angles = fingerJointAngles({ tip: c, dip: b, pip: a, mcp: a, wrist: a });
    assert.ok(Math.abs(angles[0] - Math.PI / 2) < 1e-9);
});
