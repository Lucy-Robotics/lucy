import { test } from 'node:test';
import assert from 'node:assert/strict';
import type { BoardRow, HardwareDoc } from '../src/features/hardwareConfiguration/boards/boardsModel.ts';
import {
    clampToWindow,
    initialRestDeg,
    jogDurationMs,
    setupBlockers,
    setupChoices,
    startSetup,
    withDirection,
    withMarks,
    withMax,
    withMin,
    withRest,
} from '../src/features/hardwareConfiguration/boards/servoSetupModel.ts';

const doc = (): HardwareDoc => ({
    actuators: [
        { id: 'neck', board: 'torso', servo_type: '270', enabled: true, default: Math.PI / 2, direction: 1 },
        { id: 'jaw', board: 'torso', servo_type: '180', enabled: false },
    ],
});

const near = (actual: number, expected: number) => assert.ok(Math.abs(actual - expected) < 1e-9, `${actual} != ${expected}`);

test('setup starts with a 30 degree reach each side of the rest, not moved yet', () => {
    assert.deepEqual(startSetup(doc(), 'neck'), { min: 60, max: 120, rest: 90, position: null });
});

test('the starting range stays inside the travel', () => {
    const low = doc();
    low.actuators![0].default = (10 * Math.PI) / 180;
    assert.deepEqual(startSetup(low, 'neck'), { min: 0, max: 40, rest: 10, position: null });
    const high = doc();
    high.actuators![0].default = (265 * Math.PI) / 180;
    assert.deepEqual(startSetup(high, 'neck'), { min: 235, max: 270, rest: 265, position: null });
});

test('a row without a default starts at the middle of its travel', () => {
    assert.equal(initialRestDeg(doc(), 'jaw'), 90);
});

test('typing a lower minimum widens the range downwards', () => {
    const state = withMin(startSetup(doc(), 'neck'), 10, 270);
    assert.deepEqual([state.min, state.max], [10, 120]);
});

test('typing a higher maximum widens the range upwards, up to the travel', () => {
    const state = startSetup(doc(), 'neck');
    assert.equal(withMax(state, 200, 270).max, 200);
    assert.equal(withMax(state, 999, 270).max, 270);
});

test('the minimum cannot go below zero or reach the maximum', () => {
    const state = startSetup(doc(), 'neck');
    assert.equal(withMin(state, -20, 270).min, 0);
    assert.equal(withMin(state, 500, 270).min, 119);
});

test('the maximum cannot go under the minimum', () => {
    const state = startSetup(doc(), 'neck');
    assert.equal(withMax(state, 10, 270).max, 61);
});

test('narrowing the range pulls the rest and the position inside it', () => {
    const state = withMin({ ...startSetup(doc(), 'neck'), position: 70 }, 100, 270);
    assert.equal(state.min, 100);
    assert.equal(state.rest, 100);
    assert.equal(state.position, 100);
    const wide = withMax({ ...startSetup(doc(), 'neck'), position: 115 }, 100, 270);
    assert.deepEqual([wide.max, wide.rest, wide.position], [100, 90, 100]);
});

test('the rest stays between the minimum and the maximum', () => {
    const state = startSetup(doc(), 'neck');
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
