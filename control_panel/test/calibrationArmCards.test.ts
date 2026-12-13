import { test } from 'node:test';
import assert from 'node:assert/strict';
import { armMoved, describeArm } from '../src/features/hardwareConfiguration/calibration/armCards.ts';

const arm = (open: boolean, state: string) => ({ serial: 'S', port: '/dev/x', open, preset: 'so101_S', state });
const joint = (ticks: number | null) => [{ name: 'Rotation', min_span: 0, full_turn: false, ticks }];

test('arm cards say what each arm needs', () => {
    assert.equal(describeArm(arm(true, 'match')).tone, 'ok');
    assert.equal(describeArm(arm(true, 'offsets_differ')).tone, 'todo');
    assert.equal(describeArm(arm(true, 'no_binding')).tone, 'todo');
    assert.match(describeArm(arm(false, 'unknown')).title, /Leader/);
});

test('an arm counts as moved past a few ticks only', () => {
    assert.equal(armMoved(joint(2000), joint(2010)), false);
    assert.equal(armMoved(joint(2000), joint(2100)), true);
    assert.equal(armMoved(joint(null), joint(2100)), false);
});
