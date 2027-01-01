import { test } from 'node:test';
import assert from 'node:assert/strict';
import type { JointControlState } from '@panel/Constants/robotTypes.ts';
import type { ActionInfo, Controls } from '../bindings.ts';
import { jointSpeeds } from '../jointSpeeds.ts';
import { advanced, heldPose, MAX_LEAD_RAD, slackOf, stopPose } from '../jointTarget.ts';

const DEGREE = Math.PI / 180;
const ACTIONS: ActionInfo[] = [
    { action: 'deadman', input: 'button', label: 'Deadman', hint: '', required: true },
    { action: 'slow', input: 'button', label: 'Slow', hint: '' },
    { action: 'left', input: 'button', label: 'Left', hint: '', joint: 'Roll', degrees_per_s: 60 },
    { action: 'right', input: 'button', label: 'Right', hint: '', joint: 'Roll', degrees_per_s: -60 },
    { action: 'elbow', input: 'axis', label: 'Elbow', hint: '', joint: 'Elbow', degrees_per_s: -30 },
];
const CONTROLS: Controls = { deadman: 0, slow: 1, left: 2, right: 3, elbow: { axis: 0, invert: false, deadzone: 0.15 } };
const joy = (axis: number, ...pressed: number[]) => ({ axes: [axis], buttons: [0, 1, 2, 3].map((i) => Number(pressed.includes(i))) });
const joint = (over: Partial<JointControlState> = {}): JointControlState => ({
    name: 'Elbow', currentValue: 0, targetValue: 0, actualValue: 0, minValue: -1, maxValue: 1, type: 'revolute', category: 'arm', ...over,
});

test('a full stick moves the joint at the speed of the description, and no faster', () => {
    assert.deepEqual(jointSpeeds(joy(1), CONTROLS, ACTIONS), { Elbow: -30 * DEGREE });
    assert.deepEqual(jointSpeeds(joy(-3), CONTROLS, ACTIONS), { Elbow: 30 * DEGREE });
});

test('a stick in its deadzone asks for nothing, and starts slowly out of it', () => {
    assert.deepEqual(jointSpeeds(joy(0.14), CONTROLS, ACTIONS), {});
    assert.ok(Math.abs(jointSpeeds(joy(0.3), CONTROLS, ACTIONS).Elbow) < 3 * DEGREE);
});

test('slow divides the speed by five, and two opposite buttons cancel', () => {
    assert.ok(Math.abs(jointSpeeds(joy(0, 1, 2), CONTROLS, ACTIONS).Roll - 12 * DEGREE) < 1e-9);
    assert.deepEqual(jointSpeeds(joy(0, 2, 3), CONTROLS, ACTIONS), {});
});

test('an unbound action moves nothing', () => {
    assert.deepEqual(jointSpeeds(joy(1, 2), { ...CONTROLS, left: null, elbow: null }, ACTIONS), {});
});

test('the target starts from the pose the arm holds and stays close to the measured joint', () => {
    const held = joint({ currentValue: 0.1, actualValue: 0.05 });
    assert.deepEqual(advanced({}, { Elbow: 1 }, [held], 0.05), { Elbow: 0.15000000000000002 });
    let target = {};
    for (let i = 0; i < 100; i += 1) target = advanced(target, { Elbow: 1 }, [held], 0.05);
    assert.ok((target as Record<string, number>).Elbow <= 0.05 + MAX_LEAD_RAD);
});

test('the target stops at the joint limits', () => {
    assert.deepEqual(advanced({}, { Elbow: 1 }, [joint({ currentValue: 0.99, actualValue: 0.99 })], 1), { Elbow: 1 });
    assert.deepEqual(advanced({}, { Elbow: -1 }, [joint({ currentValue: -0.99, actualValue: -0.99 })], 1), { Elbow: -1 });
});

test('a joint without feedback, or far out of its limits, does not move', () => {
    assert.deepEqual(advanced({}, { Elbow: 1 }, [joint({ actualValue: undefined })], 0.05), {});
    assert.deepEqual(advanced({}, { Elbow: 1 }, [joint({ currentValue: -2, actualValue: -2 })], 0.05), {});
});

test('a joint still on its way to another pose is held where it is', () => {
    assert.deepEqual(heldPose([joint({ currentValue: 0.9, actualValue: 0.2 }), joint({ name: 'Roll' })]), { Elbow: 0.2 });
});

test('the stop is where the joint is now: measured, then moved on since', () => {
    const recent = [{ Elbow: 0.2 }, { Elbow: 0.22 }, { Elbow: 0.24 }];
    const { Elbow } = stopPose(recent, {}, [joint({ actualValue: 0.15 }), joint({ name: 'Roll' })]);
    assert.ok(Math.abs(Elbow - 0.19) < 1e-9);
});

test('a joint against an obstacle stops at its measured angle', () => {
    assert.deepEqual(stopPose([{ Elbow: 0.3 }, { Elbow: 0.3 }], {}, [joint({ actualValue: 0.15 })]), { Elbow: 0.15 });
});

test('a loaded joint that sags under its target does not go lower at each stop', () => {
    const SAG = 0.03;
    let arm = joint({ currentValue: 0.5, actualValue: 0.5 - SAG });
    for (let press = 0; press < 20; press += 1) {
        const target = { Elbow: arm.currentValue };
        const { Elbow } = stopPose([target, target], slackOf([arm]), [arm]);
        arm = joint({ currentValue: Elbow, actualValue: Elbow - SAG });
    }
    assert.ok(Math.abs(arm.currentValue - 0.5) < 1e-9);
});
