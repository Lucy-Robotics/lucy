import { test } from 'node:test';
import assert from 'node:assert/strict';
import type { JointControlState } from '@panel/Constants/robotTypes.ts';
import type { ActionInfo, Controls } from '../bindings.ts';
import { jointSpeeds, triggerSpeeds } from '../jointSpeeds.ts';
import { jointTarget, MAX_LEAD_RAD } from '../jointTarget.ts';

const DEGREE = Math.PI / 180;
const ACTIONS: ActionInfo[] = [
    { action: 'deadman', input: 'button', label: 'Deadman', hint: '', required: true },
    { action: 'slow', input: 'axis', label: 'Slow', hint: '' },
    { action: 'left', input: 'button', label: 'Left', hint: '', joint: 'Roll', degrees_per_s: 60 },
    { action: 'right', input: 'button', label: 'Right', hint: '', joint: 'Roll', degrees_per_s: -60 },
    { action: 'jaw', input: 'axis', label: 'Jaw', hint: '', joint: 'Jaw', degrees_per_s: 100, released_at: 'max' },
    { action: 'elbow', input: 'axis', label: 'Elbow', hint: '', joint: 'Elbow', degrees_per_s: -30 },
];
const CONTROLS: Controls = { deadman: 0, slow: { axis: 1, invert: false, deadzone: 0 }, jaw: { axis: 2, invert: false, deadzone: 0 }, left: 2, right: 3, elbow: { axis: 0, invert: false, deadzone: 0.15 } };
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

test('slow follows its trigger down to a fifth, fine divides by ten, and two opposite buttons cancel', () => {
    const rolling = (pull: number, fine = false) =>
        jointSpeeds({ axes: [0, 0 - pull], buttons: [0, 0, 1, 0] }, CONTROLS, ACTIONS, fine).Roll / DEGREE;
    assert.deepEqual([rolling(0), rolling(0.5), rolling(1), rolling(0, true)].map((speed) => Math.round(speed * 10) / 10), [60, 36, 12, 6]);
    assert.deepEqual(jointSpeeds(joy(0, 2, 3), CONTROLS, ACTIONS), {});
});

test('an unbound action moves nothing', () => {
    const unbound = { ...CONTROLS, left: null, elbow: null, jaw: null };
    assert.deepEqual(jointSpeeds(joy(1, 2), unbound, ACTIONS), {});
    assert.deepEqual(triggerSpeeds(joy(1, 2), unbound, ACTIONS, [jaw(0)], ({ currentValue }) => currentValue, new Set(), 0.05), {});
});

const NOTHING_GRIPS = new Set<string>();
const JAW_GRIPS = new Set(['Jaw']);
const near = (actual: number, expected: number) => assert.ok(Math.abs(actual - expected) < 1e-9, `${actual} is not ${expected}`);
function jaw(angle: number, measured = angle): JointControlState {
    return joint({ name: 'Jaw', currentValue: angle, actualValue: measured, minValue: 0, maxValue: 2 });
}
const jawSpeed = (pull: number, angle: number, met = new Set<string>()) =>
    (triggerSpeeds({ axes: [0, 0, 0 - pull], buttons: [] }, CONTROLS, ACTIONS, [jaw(angle)], ({ currentValue }) => currentValue, met, 0.05).Jaw ?? 0) / DEGREE;

test('the jaw goes where the trigger is: released is open, fully pressed is closed', () => {
    assert.equal(jawSpeed(0, 2), 0);
    assert.equal(jawSpeed(1, 0), 0);
    assert.equal(jawSpeed(0.5, 1), 0);
    near(jawSpeed(1, 2), -100);
    assert.ok(jawSpeed(0.5, 1.02) > -100 && jawSpeed(0.5, 1.02) < 0);
});

test('a closed jaw opens slowly at first, then follows the trigger once it met it', () => {
    const met = new Set<string>();
    near(jawSpeed(0, 0, met), 25);
    near(jawSpeed(0.5, 2, met), -100);
    near(jawSpeed(0, 1, met), 100);
});

test('the target starts from the pose the arm holds and stays close to the measured joint', () => {
    const held = joint({ currentValue: 0.1, actualValue: 0.05 });
    const target = jointTarget();
    near(target.advance({ Elbow: 1 }, [held], 0.05, NOTHING_GRIPS)!.Elbow, 0.15);
    for (let i = 0; i < 100; i += 1) target.advance({ Elbow: 1 }, [held], 0.05, NOTHING_GRIPS);
    near(target.of(held), 0.05 + MAX_LEAD_RAD);
});

test('the target stops at the joint limits', () => {
    for (const end of [1, -1]) {
        const at = joint({ currentValue: 0.99 * end, actualValue: 0.99 * end });
        assert.deepEqual(jointTarget().advance({ Elbow: end }, [at], 1, NOTHING_GRIPS), { Elbow: end });
    }
});

test('a joint without feedback, or far out of its limits, does not move', () => {
    assert.equal(jointTarget().advance({ Elbow: 1 }, [joint({ actualValue: undefined })], 0.05, NOTHING_GRIPS), null);
    const outside = jointTarget().advance({ Elbow: 1 }, [joint({ currentValue: -2, actualValue: -2 })], 0.05, NOTHING_GRIPS);
    assert.deepEqual(outside, { Elbow: -2 });
});

test('a joint still on its way to another pose is held where it is', () => {
    const pose = jointTarget().advance({ Roll: 1 }, [joint({ currentValue: 0.9, actualValue: 0.2 }), joint({ name: 'Roll' })], 0.05, NOTHING_GRIPS);
    assert.deepEqual(pose, { Elbow: 0.2, Roll: 0.05 });
});

test('a joint stops where it is when its stick is released, while another one goes on', () => {
    const target = jointTarget();
    const arm = [joint({ actualValue: 0 }), joint({ name: 'Roll' })];
    for (let i = 0; i < 5; i += 1) target.advance({ Elbow: 0.4, Roll: 0.4 }, arm, 0.05, NOTHING_GRIPS);
    near(target.of(arm[0]), 0.1);
    near(target.advance({ Roll: 0.4 }, arm, 0.05, NOTHING_GRIPS)!.Elbow, 0.02);
    near(target.advance({ Roll: 0.4 }, arm, 0.05, NOTHING_GRIPS)!.Elbow, 0.02);
});

test('a joint against an obstacle stops at its measured angle', () => {
    const target = jointTarget();
    for (let i = 0; i < 20; i += 1) target.advance({ Elbow: 1 }, [joint()], 0.05, NOTHING_GRIPS);
    near(target.stop([joint()], NOTHING_GRIPS)!.Elbow, 0);
});

test('a loaded joint that sags under its target does not go lower at each stop', () => {
    const SAG = 0.03;
    let arm = joint({ currentValue: 0.5, actualValue: 0.5 - SAG });
    for (let press = 0; press < 20; press += 1) {
        const target = jointTarget();
        target.advance({ Elbow: 1e-9 }, [arm], 0.05, NOTHING_GRIPS);
        const { Elbow } = target.stop([arm], NOTHING_GRIPS)!;
        arm = joint({ currentValue: Elbow, actualValue: Elbow - SAG });
    }
    assert.ok(Math.abs(arm.currentValue - 0.5) < 1e-6);
});

test('a jaw that holds an object keeps its grip when it stops, and when it starts again', () => {
    const target = jointTarget();
    for (let i = 0; i < 20; i += 1) target.advance({ Jaw: -2 }, [jaw(1)], 0.05, JAW_GRIPS);
    const held = target.stop([jaw(1)], JAW_GRIPS)!.Jaw;
    near(held, 1 - MAX_LEAD_RAD);
    const again = jaw(held, 1.01);
    assert.ok(target.advance({ Jaw: -2 }, [again], 0.05, JAW_GRIPS)!.Jaw <= held);
});

test('a jaw that closes on nothing stops where it is', () => {
    const target = jointTarget();
    let measured = 1;
    for (let i = 0; i < 6; i += 1) {
        target.advance({ Jaw: -1 }, [jaw(1, measured)], 0.05, JAW_GRIPS);
        measured -= 0.05;
    }
    const last = target.of(jaw(1));
    const stopped = target.stop([jaw(1, measured)], JAW_GRIPS)!.Jaw;
    assert.ok(stopped < measured && stopped >= measured - 0.1 - 1e-9, `${stopped} ${measured} ${last}`);
});
