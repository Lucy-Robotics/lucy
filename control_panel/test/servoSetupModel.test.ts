import { test } from 'node:test';
import assert from 'node:assert/strict';
import type { BoardRow, HardwareDoc } from '../src/features/hardwareConfiguration/boards/boardsModel.ts';
import {
    clampToWindow,
    initialRestDeg,
    jogDurationMs,
    jogWindow,
    markPosition,
    marksComplete,
    setupBlockers,
    setupChoices,
    startSetup,
    widenReach,
    withDirection,
    withMarks,
} from '../src/features/hardwareConfiguration/boards/servoSetupModel.ts';

const doc = (): HardwareDoc => ({
    actuators: [
        { id: 'neck', board: 'torso', servo_type: '270', enabled: true, default: Math.PI / 2, direction: 1 },
        { id: 'jaw', board: 'torso', servo_type: '180', enabled: false },
    ],
});

const near = (actual: number, expected: number) => assert.ok(Math.abs(actual - expected) < 1e-9, `${actual} != ${expected}`);

test('setup starts at the row rest with a 30 degree reach and full travel as marks', () => {
    const state = startSetup(doc(), 'neck');
    assert.equal(state.reach, 30);
    assert.equal(state.position, null);
    assert.deepEqual(state.marks, { min: 0, max: 270, rest: 90 });
});

test('a row without a default starts at the middle of its travel', () => {
    assert.equal(initialRestDeg(doc(), 'jaw'), 90);
});

test('the jog window is the reach around rest, kept inside the travel', () => {
    assert.deepEqual(jogWindow(90, 30, 180), { min: 60, max: 120 });
    assert.deepEqual(jogWindow(10, 30, 180), { min: 0, max: 40 });
    assert.deepEqual(jogWindow(170, 30, 180), { min: 140, max: 180 });
});

test('a target outside the window is clamped to its edge', () => {
    const window = jogWindow(90, 30, 180);
    assert.equal(clampToWindow(200, window), 120);
    assert.equal(clampToWindow(-5, window), 60);
    assert.equal(clampToWindow(100, window), 100);
});

test('widening adds 10 degrees and stops at the full travel', () => {
    assert.equal(widenReach(30, 180), 40);
    assert.equal(widenReach(175, 180), 180);
    assert.throws(() => widenReach(30, 180, 0));
});

test('a jog takes at least 300 ms and scales with the distance at 40 degrees per second', () => {
    assert.equal(jogDurationMs(null, 100), 300);
    assert.equal(jogDurationMs(90, 91), 300);
    assert.equal(jogDurationMs(60, 120), 1500);
});

test('marking before moving is refused', () => {
    assert.throws(() => markPosition(startSetup(doc(), 'neck'), 'min'), /Move the servo/);
});

test('marks follow the position and must keep min below rest below max', () => {
    let state = { ...startSetup(doc(), 'neck'), position: 60 };
    state = markPosition(state, 'min');
    state = markPosition({ ...state, position: 120 }, 'max');
    state = markPosition({ ...state, position: 90 }, 'rest');
    assert.deepEqual(state.marks, { min: 60, max: 120, rest: 90 });
    assert.equal(marksComplete(state), true);
    assert.throws(() => markPosition({ ...state, position: 130 }, 'rest'), /min <= rest <= max/);
});

test('the wizard needs all three marks before saving', () => {
    const state = markPosition({ ...startSetup(doc(), 'neck'), position: 60 }, 'min');
    assert.equal(marksComplete(state), false);
});

test('the marks are saved in radians without touching the input document', () => {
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
