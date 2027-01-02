import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Vector3 } from 'three';
import type { JointControlState } from '@panel/Constants/robotTypes.ts';
import type { ActionInfo, Controls } from '../bindings.ts';
import { jointSpeeds, pacedSteps, triggerAngles } from '../jointSpeeds.ts';
import { jointTarget, loadedJaws, MAX_LEAD_RAD, triggerGoals } from '../jointTarget.ts';

const DEGREE = Math.PI / 180;
const ACTIONS: ActionInfo[] = [
    { action: 'deadman', input: 'button', label: 'Deadman', hint: '', required: true },
    { action: 'slow', input: 'axis', label: 'Slow', hint: '' },
    { action: 'left', input: 'button', label: 'Left', hint: '', joint: 'Roll', degrees_per_s: 60 },
    { action: 'right', input: 'button', label: 'Right', hint: '', joint: 'Roll', degrees_per_s: -60 },
    { action: 'jaw', input: 'axis', label: 'Jaw', hint: '', joint: 'Jaw', released_at: 'max' },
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

test('a step keeps its length on short ticks, and what is left of it can be dropped', () => {
    const steps = pacedSteps();
    const travelled = (ticks: number[], step = 0.005) => ticks.reduce((way, seconds, i) =>
        way + steps.velocity(new Vector3(i === 0 ? step : 0, 0, 0), seconds).x * seconds, 0);
    for (const ticks of [[0.05], [0.1], Array(6).fill(0.01), [0.01, 0, 0.049]]) near(travelled(ticks), 0.005);
    near(travelled([0.01]), 0.001);
    steps.drop();
    near(travelled([0.05], 0), 0);
});

test('an unbound action moves nothing', () => {
    const unbound = { ...CONTROLS, left: null, elbow: null, jaw: null };
    assert.deepEqual(jointSpeeds(joy(1, 2), unbound, ACTIONS), {});
    assert.deepEqual(triggerAngles(joy(1, 2), unbound, ACTIONS, [jaw(0)]), {});
});

const near = (actual: number, expected: number) => assert.ok(Math.abs(actual - expected) < 1e-9, `${actual} is not ${expected}`);
function jaw(angle: number, measured = angle): JointControlState {
    return joint({ name: 'Jaw', currentValue: angle, actualValue: measured, minValue: 0, maxValue: 2 });
}
test('the jaw goes where the trigger is: released is open, fully pressed is closed', () => {
    const jawAt = (pull: number, at = jaw(1)) => triggerAngles({ axes: [0, 0, 0 - pull], buttons: [] }, CONTROLS, ACTIONS, [at]).Jaw;
    assert.deepEqual([0, 0.25, 1, 3].map((pull) => jawAt(pull)), [2, 1.5, 0, 0]);
    assert.equal(jawAt(1, { ...jaw(1), actualValue: undefined }), undefined);
});

test('the target starts from the pose the arm holds and stays close to the measured joint', () => {
    const held = joint({ currentValue: 0.1, actualValue: 0.05 });
    const target = jointTarget();
    near(target.advance({ Elbow: 1 }, [held], 0.05)!.Elbow, 0.15);
    for (let i = 0; i < 100; i += 1) target.advance({ Elbow: 1 }, [held], 0.05);
    near(target.of(held), 0.05 + MAX_LEAD_RAD);
});

test('the target stops at the joint limits', () => {
    for (const end of [1, -1]) {
        const at = joint({ currentValue: 0.99 * end, actualValue: 0.99 * end });
        assert.deepEqual(jointTarget().advance({ Elbow: end }, [at], 1), { Elbow: end });
    }
});

test('a joint without feedback, or far out of its limits, does not move', () => {
    assert.equal(jointTarget().advance({ Elbow: 1 }, [joint({ actualValue: undefined })], 0.05), null);
    const outside = jointTarget().advance({ Elbow: 1 }, [joint({ currentValue: -2, actualValue: -2 })], 0.05);
    assert.deepEqual(outside, { Elbow: -2 });
});

test('a joint that rests just past its limit does not hold the others back', () => {
    for (const end of [1, -1]) {
        const at = joint({ currentValue: 1.0005 * end, actualValue: 1.0005 * end });
        const pose = jointTarget().advance({ Elbow: end, Roll: 1 }, [at, joint({ name: 'Roll' })], 0.05, [], ['Elbow', 'Roll']);
        assert.deepEqual(pose, { Elbow: end, Roll: 0.05 });
    }
});

test('a joint still on its way to another pose is held where it is', () => {
    const pose = jointTarget().advance({ Roll: 1 }, [joint({ currentValue: 0.9, actualValue: 0.2 }), joint({ name: 'Roll' })], 0.05);
    assert.deepEqual(pose, { Elbow: 0.2, Roll: 0.05 });
});

function heldWith(measured: number[], loads: [string, number][], unbound = jaw(0, 1)) {
    const target = jointTarget();
    for (const angle of measured) target.watchGrips(loadedJaws(ACTIONS, new Map(loads)), [{ ...unbound, actualValue: angle }]);
    return target.advance({ Elbow: 1 }, [joint(), unbound], 0.05)!;
}

test('moving another joint keeps the grip of a jaw without a trigger, and stops one still on its way', () => {
    const still = Array(4).fill(1);
    assert.equal(heldWith(still, [['Jaw', 0.5]]).Jaw, undefined);
    assert.equal(heldWith(still, []).Jaw, undefined);
    assert.equal(heldWith(still, [['Jaw', 0.02]]).Jaw, 1);
    assert.equal(heldWith([1.4, 1.2, 1.1, 1], [['Jaw', 0.5]]).Jaw, 1);
    assert.equal(heldWith([1], [['Jaw', 0.5]]).Jaw, 1);
});

test('a joint stops where it is when its stick is released, while another one goes on', () => {
    const target = jointTarget();
    const arm = [joint({ actualValue: 0 }), joint({ name: 'Roll' })];
    for (let i = 0; i < 5; i += 1) target.advance({ Elbow: 0.4, Roll: 0.4 }, arm, 0.05);
    near(target.of(arm[0]), 0.1);
    near(target.advance({ Roll: 0.4 }, arm, 0.05)!.Elbow, 0.02);
    near(target.advance({ Roll: 0.4 }, arm, 0.05)!.Elbow, 0.02);
});

test('a joint against an obstacle stops at its measured angle', () => {
    const target = jointTarget();
    for (let i = 0; i < 20; i += 1) target.advance({ Elbow: 1 }, [joint()], 0.05);
    near(target.stop([joint()])!.Elbow, 0);
});

test('a loaded joint that sags under its target does not go lower at each stop', () => {
    const SAG = 0.03;
    let arm = joint({ currentValue: 0.5, actualValue: 0.5 - SAG });
    for (let press = 0; press < 20; press += 1) {
        const target = jointTarget();
        target.advance({ Elbow: 1e-9 }, [arm], 0.05);
        const { Elbow } = target.stop([arm])!;
        arm = joint({ currentValue: Elbow, actualValue: Elbow - SAG });
    }
    assert.ok(Math.abs(arm.currentValue - 0.5) < 1e-6);
});

function releasedJaw(held: number, goals: number[], measured: number[]) {
    const triggers = triggerGoals();
    goals.forEach((Jaw, i) => triggers.follow({ Jaw }, [jaw(held, measured[i])]));
    return triggers.stop([jaw(held, measured.at(-1))]).Jaw;
}

test('a jaw that presses on an object keeps its grip when the deadman is released', () => {
    assert.equal(releasedJaw(0, Array(8).fill(0), Array(8).fill(1)), 0);
});

test('a jaw that settled on the object just before the release keeps its grip too', () => {
    assert.equal(releasedJaw(2, Array(5).fill(0.9), [1.2, 1, 1, 1, 1]), 0.9);
    assert.equal(releasedJaw(0, [0], [1]), 0);
});

test('a jaw on its way stops where it is when the deadman is released', () => {
    assert.equal(releasedJaw(2, [0, 0, 0], [2, 1.6, 1.2]), 1.2);
});

test('a goal the jaw has not started to follow is forgotten when the deadman is released', () => {
    assert.equal(releasedJaw(0.5, [2], [0.5]), 0.5);
    assert.equal(releasedJaw(2, [2, 2, 2, 2, 2, 2, 0], Array(7).fill(2)), 2);
});

test('a trigger that does not move asks for nothing new', () => {
    const triggers = triggerGoals();
    assert.deepEqual([1, 0.5, 0.5, 2].map((Jaw) => triggers.follow({ Jaw }, [jaw(1)])), [false, true, false, true]);
});

function pressureOf(goals: number[], measured: number[], loads: number[] = []) {
    const triggers = triggerGoals();
    return goals.map((Jaw, i) => {
        triggers.follow({ Jaw }, [jaw(measured[0], measured[i])]);
        return triggers.pressure(ACTIONS, new Map(loads.length ? [['Jaw', loads[i]]] : []));
    });
}

test('a jaw that travels presses on nothing, however far its goal is', () => {
    const travel = Array.from({ length: 16 }, (_, i) => Math.max(0, 2 - Math.max(0, i - 2) * 0.17));
    assert.deepEqual(pressureOf(travel.map(() => 0), travel), travel.map(() => 0));
    assert.deepEqual(pressureOf(travel.map(() => 2), [...travel].reverse()), travel.map(() => 0));
});

test('a jaw at the end of its travel, or held open, presses on nothing', () => {
    assert.equal(pressureOf(Array(9).fill(0), Array(9).fill(4 * DEGREE)).at(-1), 0);
    assert.equal(pressureOf(Array(9).fill(2), Array(9).fill(1)).at(-1), 0);
});

test('on an object, the force grows with the trigger and falls with it', () => {
    const goals = [1, 0.8, 0.5, 0.2, 0.9].flatMap((goal) => Array(6).fill(goal));
    const settled = pressureOf(goals, goals.map(() => 1)).filter((_, i) => i % 6 === 5);
    assert.equal(settled[0], 0);
    assert.ok(settled[1] > 0 && settled[2] > settled[1] && settled[3] === 1 && settled[4] < settled[1], `${settled}`);
});

test('with a measured load, the force is that load, once the jaw is still with its goal beyond it', () => {
    const closing = [2, 1.6, 1.2, 1, 1, 1, 1, 1];
    const felt = pressureOf(closing.map(() => 0.9), closing, closing.map((_, i) => (i ? 0.9 : 0)));
    assert.deepEqual(felt.map((force) => force > 0), [false, false, false, false, false, false, true, true]);
    const force = (load: number, goal = 0.9) => pressureOf(Array(6).fill(goal), Array(6).fill(1), Array(6).fill(load)).at(-1)!;
    assert.deepEqual([force(0.1, 0), force(0.9, 1 - DEGREE), force(0.9, 1.5)], [0, 0, 0]);
    assert.ok(force(0.3) > 0 && force(0.3) < force(0.6) && force(0.6) < force(0.95), 'grows');
    assert.equal(force(1), 1);
    assert.equal(force(-0.6), force(0.6));
});
