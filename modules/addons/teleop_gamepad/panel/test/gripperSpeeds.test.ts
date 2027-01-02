import '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Vector3 } from 'three';
import type { JointControlState } from '@panel/Constants/robotTypes.ts';
import { gripperArm } from '../gripperSpeeds.ts';
import { jointTarget, MAX_LEAD_RAD } from '../jointTarget.ts';
import { ARM_URDF } from './armUrdf.ts';

const DEGREE = Math.PI / 180;
const TICK_S = 0.05;
const LOWEST_M = 0.035;
const LIMIT = 1.7;
const WRIST = new Set(['Wrist', 'Jaw']);
const START = [0.2, 0.2, 0.2, 0.3];
const at = ({ currentValue }: JointControlState) => currentValue;

function joints(...angles: number[]): JointControlState[] {
    return ['Base', 'Shoulder', 'Elbow', 'Wrist'].map((name, i) => ({
        name, currentValue: angles[i], targetValue: angles[i], actualValue: angles[i], minValue: -LIMIT, maxValue: LIMIT, type: 'revolute', category: 'arm',
    }));
}

function tipOf([base, shoulder, elbow, wrist]: number[]): Vector3 {
    const [upper, lower, hand] = [shoulder, shoulder + elbow, shoulder + elbow + wrist];
    const reach = 0.1 * Math.sin(upper) + 0.1 * Math.cos(lower) + 0.05 * Math.cos(hand);
    const height = 0.1 + 0.1 * Math.cos(upper) - 0.1 * Math.sin(lower) - 0.05 * Math.sin(hand);
    return new Vector3(reach * Math.cos(base), reach * Math.sin(base), height);
}

function drive(start: number[], velocity: Vector3, seconds: number, others: Record<string, number> = {}, sag = 0, isWristJammed = false) {
    const arm = gripperArm(ARM_URDF, LOWEST_M)!;
    let angles = start;
    let fastest = 0;
    let lowest = Infinity;
    for (let i = 0; i < seconds / TICK_S; i += 1) {
        const states = joints(...angles);
        states[1].actualValue! += sag;
        const speeds = arm.speeds(velocity, others, WRIST, states, at, TICK_S);
        fastest = Math.max(fastest, ...Object.values(speeds).map(Math.abs));
        angles = states.map(({ name, currentValue }) => Math.min(LIMIT, Math.max(-LIMIT, currentValue + ({ ...others, ...speeds }[name] ?? 0) * TICK_S)));
        if (isWristJammed) angles[3] = start[3];
        lowest = Math.min(lowest, tipOf([angles[0], angles[1] + sag, angles[2], angles[3]]).z);
    }
    return { angles, tip: tipOf(angles), fastest, lowest };
}

test('the tool goes straight along each direction, at the speed asked, and the wrist is left alone', () => {
    for (const direction of [[0.1, 0, 0], [0, 0.1, 0], [0, 0, 0.1], [0, -0.1, 0], [0, 0, -0.1]]) {
        const velocity = new Vector3(...direction);
        const { angles, tip } = drive(START, velocity, 0.4);
        assert.ok(tip.sub(tipOf(START)).distanceTo(velocity.clone().multiplyScalar(0.4)) < 0.005, `${direction}: ${tip.toArray()}`);
        assert.equal(angles[3], START[3]);
    }
});

test('pushed past its reach, the arm stretches and no joint goes faster than 90 degrees per second', () => {
    for (const direction of [[0.225, 0, 0], [0, 0, 0.225], [-0.225, 0, 0], [0.225, 0.225, 0.225]]) {
        assert.ok(drive(START, new Vector3(...direction), 4).fastest <= 90 * DEGREE + 1e-9);
    }
    assert.ok(drive([0, 0.2, 0.2, 0], new Vector3(0.1, 0, 0), 4).tip.x > 0.22);
});

test('a stretched or folded arm stays near its line, and comes back at once when the stick is reversed', () => {
    for (const direction of [[0.15, 0, 0], [0, 0, 0.15], [0, 0.15, 0], [-0.15, 0, 0]]) {
        const velocity = new Vector3(...direction);
        const line = velocity.clone().normalize();
        const far = drive(START, velocity, 4);
        const way = far.tip.clone().sub(tipOf(START));
        assert.ok(way.clone().addScaledVector(line, -way.dot(line)).length() < 0.045, `${direction}: ${way.toArray()}`);
        const back = drive(far.angles, velocity.clone().negate(), 1).tip.sub(far.tip);
        assert.ok(back.dot(line) < -0.06, `${direction}: ${back.toArray()}`);
    }
});

test('a wrist that tilts towards the table stops when the arm cannot lift', () => {
    const arm = gripperArm(ARM_URDF, LOWEST_M)!;
    const states = joints(0, 1.2, 0.95, -1.4);
    states[1].minValue = 1.2;
    states[2].minValue = 0.95;
    const tilt = (speed: number) => arm.speeds(new Vector3(), { Wrist: speed }, WRIST, states, at, TICK_S).Wrist;
    assert.ok(Math.abs(tilt(0.5)) < 1e-5);
    assert.equal(tilt(-0.5), undefined);
});

const ABOVE_THE_TABLE = [0, 0.7, 0.4, 0.3];

test('the tool stops at the lowest height, also while it moves sideways, and comes back up', () => {
    const fast = drive(ABOVE_THE_TABLE, new Vector3(0, 0, -0.225), 2);
    assert.ok(fast.lowest > LOWEST_M - 0.001 && fast.tip.z < LOWEST_M + 0.003, `${fast.lowest}`);
    const slanted = drive(ABOVE_THE_TABLE, new Vector3(0, 0.1, -0.225), 2);
    assert.ok(slanted.lowest > LOWEST_M - 0.002, `${slanted.lowest}`);
    assert.ok(drive(fast.angles, new Vector3(0, 0, 0.1), 0.5).tip.z > fast.tip.z + 0.04);
});

test('a wrist that tilts down at the lowest height lifts the arm instead of pushing the tool into the table', () => {
    const low = drive([0, 1, 0.5, -1.4], new Vector3(0, 0, -0.1), 2).angles;
    const tilted = drive(low, new Vector3(), 0.5, { Wrist: 1.5 });
    assert.ok(tilted.angles[3] > low[3] + 0.7);
    assert.ok(tilted.lowest > LOWEST_M - 0.002, `${tilted.lowest}`);
});

test('whatever the sticks and the wrist do together, the tool stays above the lowest height', () => {
    const ways = [-1, 0, 1];
    for (const start of [ABOVE_THE_TABLE, [0, 1, 0.5, -1.4], [0.5, 0.4, 0.9, 0], [0, 0.9, 0.1, -0.4]]) {
        for (const [x, y, z, wrist] of ways.flatMap((a) => ways.flatMap((b) => ways.flatMap((c) => ways.map((d) => [a, b, c, d]))))) {
            const { lowest } = drive(start, new Vector3(x, y, z).multiplyScalar(0.225), 1, { Wrist: wrist * 90 * DEGREE });
            assert.ok(lowest > LOWEST_M - 0.002, `${start} ${[x, y, z, wrist]}: ${lowest}`);
        }
    }
});

test('an arm that hangs under its target stops on its measured height', () => {
    const sagging = drive(ABOVE_THE_TABLE, new Vector3(0, 0, -0.1), 2, {}, 0.05);
    assert.ok(sagging.lowest > LOWEST_M - 0.002, `${sagging.lowest}`);
});

test('a wrist that should lift the tool but is jammed does not let the arm go down in its place', () => {
    const jammed = drive(ABOVE_THE_TABLE, new Vector3(0.1, 0, -0.1), 4, { Wrist: -3 }, 0, true);
    assert.ok(jammed.lowest > LOWEST_M - 0.002, `${jammed.lowest}`);
});

test('the tool goes down more slowly as its measured height gets near the lowest one', () => {
    const from = drive(ABOVE_THE_TABLE, new Vector3(0, 0, 0.1), 0.2).angles;
    const before = tipOf(from).z;
    const after = drive(from, new Vector3(0, 0, -0.225), TICK_S).tip.z;
    assert.ok(before - LOWEST_M < 0.03 && after < before, `${before} ${after}`);
    assert.ok(before - after < (before - LOWEST_M) * 0.11, `${before - after}`);
});

test('a joint of the wrist pushed against its limit is held there, not let go', () => {
    const own = new Set(['Elbow', 'Wrist']);
    const pushed = { Elbow: 90 * DEGREE, Wrist: 1 };
    const { Wrist } = gripperArm(ARM_URDF, LOWEST_M)!.speeds(new Vector3(), pushed, own, joints(0, -LIMIT, 1.5, LIMIT), at, TICK_S);
    assert.ok(Wrist > 0 && Wrist < 1e-5, `${Wrist}`);
});

test('a joint at its limit stays pushed against it, and the others do not take the tool off its line', () => {
    const arm = gripperArm(ARM_URDF, 0)!;
    const states = joints(0, 0.5, 0.5, 0);
    states[1].maxValue = 0.5;
    const speeds = arm.speeds(new Vector3(0, 0, -0.1), {}, WRIST, states, at, TICK_S);
    assert.ok(speeds.Shoulder > 0);
    assert.ok(Math.abs(tipOf([0, 0.5, 0.5 + speeds.Elbow * TICK_S, 0]).x - tipOf([0, 0.5, 0.5, 0]).x) < 0.0005);
});

test('without a push, feedback from every joint, or a tool point, nothing moves', () => {
    const arm = gripperArm(ARM_URDF, 1)!;
    const states = joints(0, 0.2, 0.2, 0);
    assert.deepEqual(arm.speeds(new Vector3(), { Jaw: 1 }, WRIST, states, at, TICK_S), {});
    assert.deepEqual(arm.speeds(new Vector3(1, 0, 0), {}, WRIST, states.slice(1), at, TICK_S), {});
    states[2].actualValue = undefined;
    assert.deepEqual(arm.speeds(new Vector3(1, 0, 0), {}, WRIST, states, at, TICK_S), {});
    assert.equal(gripperArm(ARM_URDF.replace(/<lucy_tcp [^>]*>/, ''), 0), null);
});

test('with one joint late, the tool stays on its line and no joint gets further ahead', () => {
    const arm = gripperArm(ARM_URDF, 0)!;
    for (const late of [0, 1, 2]) {
        const target = jointTarget();
        const states = joints(...START);
        const velocity = new Vector3(0.1, 0.1, 0.1);
        const line = velocity.clone().normalize();
        let way = new Vector3();
        for (let i = 0; i < 20; i += 1) {
            const speeds = arm.speeds(velocity, {}, WRIST, states, target.of, TICK_S);
            const pose = target.advance(speeds, states, TICK_S, [], Object.keys(speeds))!;
            way = tipOf(states.map(target.of)).sub(tipOf(START));
            assert.ok(way.clone().addScaledVector(line, -way.dot(line)).length() < 0.005, `${late}: ${way.toArray()}`);
            states.forEach((state, j) => {
                const goal = pose[state.name] ?? state.currentValue;
                assert.ok(Math.abs(goal - state.actualValue!) <= MAX_LEAD_RAD + 1e-9);
                state.actualValue! += (goal - state.actualValue!) * (j === late ? 0.1 : 1);
            });
        }
        assert.ok(way.dot(line) > 0.03, `${late}: ${way.toArray()}`);
    }
});
