import { test } from 'node:test';
import assert from 'node:assert/strict';
import type { BoardRow, HardwareDoc } from '../src/features/hardwareConfiguration/boards/boardsModel.ts';
import {
    clampToWindow,
    initialRestDeg,
    jogDurationMs,
    fitToReach,
    mappingOf,
    offsetDegOf,
    reachOf,
    setupBlockers,
    setupChoices,
    startSetup,
    withDirection,
    withMarks,
    withMax,
    withMin,
    withOffsetDeg,
    withRest,
    withScale,
} from '../src/features/hardwareConfiguration/boards/servoSetupModel.ts';

const doc = (): HardwareDoc => ({
    actuators: [
        { id: 'neck', board: 'torso', servo_type: '270', enabled: true, default: Math.PI / 2, direction: 1 },
        { id: 'jaw', board: 'torso', servo_type: '180', enabled: false },
    ],
});

const FULL = { low: 0, high: 270 };
const neckSetup = () => startSetup(doc(), 'neck', FULL);

const near = (actual: number, expected: number) => assert.ok(Math.abs(actual - expected) < 1e-9, `${actual} != ${expected}`);

test('setup starts with a 30 degree reach each side of the rest, not moved yet', () => {
    assert.deepEqual(neckSetup(), { min: 60, max: 120, rest: 90, position: null });
});

test('the starting range stays inside the travel', () => {
    const low = doc();
    low.actuators![0].default = (10 * Math.PI) / 180;
    assert.deepEqual(startSetup(low, 'neck', FULL), { min: 0, max: 40, rest: 10, position: null });
    const high = doc();
    high.actuators![0].default = (265 * Math.PI) / 180;
    assert.deepEqual(startSetup(high, 'neck', FULL), { min: 235, max: 270, rest: 265, position: null });
});

test('a row without a default starts at the middle of its travel', () => {
    assert.equal(initialRestDeg(doc(), 'jaw'), 90);
});

test('typing a lower minimum widens the range downwards', () => {
    const state = withMin(neckSetup(), 10, FULL);
    assert.deepEqual([state.min, state.max], [10, 120]);
});

test('typing a higher maximum widens the range upwards, up to the travel', () => {
    const state = neckSetup();
    assert.equal(withMax(state, 200, FULL).max, 200);
    assert.equal(withMax(state, 999, FULL).max, 270);
});

test('the minimum cannot go below zero or reach the maximum', () => {
    const state = neckSetup();
    assert.equal(withMin(state, -20, FULL).min, 0);
    assert.equal(withMin(state, 500, FULL).min, 119);
});

test('the maximum cannot go under the minimum', () => {
    const state = neckSetup();
    assert.equal(withMax(state, 10, FULL).max, 61);
});

test('narrowing the range pulls the rest and the position inside it', () => {
    const state = withMin({ ...neckSetup(), position: 70 }, 100, FULL);
    assert.equal(state.min, 100);
    assert.equal(state.rest, 100);
    assert.equal(state.position, 100);
    const wide = withMax({ ...neckSetup(), position: 115 }, 100, FULL);
    assert.deepEqual([wide.max, wide.rest, wide.position], [100, 90, 100]);
});

test('the rest stays between the minimum and the maximum', () => {
    const state = neckSetup();
    assert.equal(withRest(state, 100).rest, 100);
    assert.equal(withRest(state, 500).rest, 120);
    assert.equal(withRest(state, 0).rest, 60);
});

test('a target outside the range is clamped to its edge', () => {
    const window = { min: 60, max: 120 };
    assert.equal(clampToWindow(200, window), 120);
    assert.equal(clampToWindow(-5, window), 60);
    assert.equal(clampToWindow(100, window), 100);
});

test('a jog takes at least 300 ms and scales with the distance at 40 degrees per second', () => {
    assert.equal(jogDurationMs(null, 100), 300);
    assert.equal(jogDurationMs(90, 91), 300);
    assert.equal(jogDurationMs(60, 120), 1500);
});

test('the range is saved in radians without touching the input document', () => {
    const original = doc();
    const next = withMarks(original, 'neck', { min: 60, max: 120, rest: 90 });
    const row = next.actuators?.[0];
    near(row?.limit_min as number, Math.PI / 3);
    near(row?.limit_max as number, (2 * Math.PI) / 3);
    near(row?.default as number, Math.PI / 2);
    assert.equal('limit_min' in (original.actuators?.[0] ?? {}), false);
});

test('inverted marks are refused', () => {
    assert.throws(() => withMarks(doc(), 'neck', { min: 100, max: 50, rest: 70 }));
});

test('the direction is stored as 1 or -1', () => {
    assert.equal(withDirection(doc(), 'neck', -1).actuators?.[0].direction, -1);
});

test('only enabled servos are offered for setup', () => {
    const rows = [
        { id: 'neck', enabled: true },
        { id: 'jaw', enabled: false },
        { id: 'roll', enabled: true },
    ] as BoardRow[];
    assert.deepEqual(setupChoices(rows).map((row) => row.id), ['neck', 'roll']);
    assert.deepEqual(setupChoices([{ id: 'jaw', enabled: false }] as BoardRow[]), []);
});

test('a disabled row cannot be moved and says how to fix it', () => {
    assert.deepEqual(setupBlockers(doc(), 'neck'), []);
    assert.match(setupBlockers(doc(), 'jaw')[0], /jaw is disabled/);
});

const NECK_URDF = { lowerRad: -0.349066, upperRad: 0.349066 };
const withMapping = (extra: Record<string, unknown>): HardwareDoc => ({
    actuators: [{ id: 'neck', board: 'torso', servo_type: '270', enabled: true, offset: Math.PI / 2, ...extra }],
});

test('the reach is the whole travel when the robot model gives no limit', () => {
    assert.deepEqual(reachOf(doc(), 'neck'), { low: 0, high: 270 });
});

test('the robot model limit narrows the reach around the offset, as the hardware clamps it', () => {
    assert.deepEqual(reachOf(withMapping({}), 'neck', NECK_URDF), { low: 70, high: 110 });
});

test('a reversed direction gives the same reach', () => {
    assert.deepEqual(reachOf(withMapping({ direction: -1 }), 'neck', NECK_URDF), { low: 70, high: 110 });
});

test('a model limit outside the travel is cut to the travel', () => {
    assert.deepEqual(reachOf(withMapping({}), 'neck', { lowerRad: -3, upperRad: 5 }), { low: 0, high: 270 });
});

test('no overlap between the travel and the model limit gives no reach', () => {
    assert.equal(reachOf(withMapping({ offset: 10 }), 'neck', { lowerRad: 0, upperRad: 0.2 }), null);
});

test('the setup stays inside the reach and the rest moves into it', () => {
    const reach = { low: 70, high: 110 };
    assert.deepEqual(startSetup(withMapping({ default: (135 * Math.PI) / 180 }), 'neck', reach), {
        min: 80,
        max: 110,
        rest: 110,
        position: null,
    });
    const state = startSetup(withMapping({}), 'neck', reach);
    assert.equal(withMin(state, 0, reach).min, 70);
    assert.equal(withMax(state, 270, reach).max, 110);
});

test('the offset is typed in degrees and stored in radians without touching the input', () => {
    const original = withMapping({});
    const next = withOffsetDeg(original, 'neck', 45);
    near(next.actuators?.[0].offset as number, Math.PI / 4);
    assert.equal(offsetDegOf(next, 'neck'), 45);
    assert.equal(offsetDegOf(original, 'neck'), 90);
    assert.throws(() => withOffsetDeg(original, 'neck', Number.NaN), /offset/);
});

test('the scale must be above zero', () => {
    assert.equal(withScale(doc(), 'neck', 0.5).actuators?.[0].scale, 0.5);
    assert.throws(() => withScale(doc(), 'neck', 0), /scale/);
    assert.throws(() => withScale(doc(), 'neck', -1), /scale/);
});

test('a new offset moves the reach, and the setup is refitted inside it', () => {
    const before = withMapping({});
    const after = withOffsetDeg(before, 'neck', 120);
    const reach = reachOf(after, 'neck', NECK_URDF);
    assert.deepEqual(reach, { low: 100, high: 140 });
    const state = fitToReach(startSetup(before, 'neck', { low: 70, high: 110 }), reach!);
    assert.deepEqual([state.min, state.max], [100, 110]);
    assert.ok(state.rest >= 100 && state.rest <= 110);
});

test('a smaller scale widens the reach for the same model limit', () => {
    assert.deepEqual(reachOf(withMapping({ scale: 0.5 }), 'neck', NECK_URDF), { low: 50, high: 130 });
});

test('the mapping of a row defaults to no offset, direction 1 and scale 1', () => {
    assert.deepEqual(mappingOf(doc(), 'neck'), { offsetRad: 0, direction: 1, scale: 1 });
    assert.deepEqual(mappingOf(withMapping({ direction: -1, scale: 2 }), 'neck'), {
        offsetRad: Math.PI / 2,
        direction: -1,
        scale: 2,
    });
});
