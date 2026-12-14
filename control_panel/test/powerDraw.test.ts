import { test } from 'node:test';
import assert from 'node:assert/strict';
import { overCurrent, robotMaxCurrent } from '../src/Utils/robotPackages.ts';

test('the SO-101 supply limit is 5 A, other robots set none', () => {
    assert.equal(robotMaxCurrent('so_arm101_urdf'), 5);
    assert.equal(robotMaxCurrent('inmoov_urdf'), null);
});

test('the servos are over the limit only when their total current is', () => {
    const currents = new Map([['Rotation', 2.5], ['Pitch', 2]]);
    assert.equal(overCurrent(currents, 5), null);
    assert.equal(overCurrent(new Map([...currents, ['Elbow', 1]]), 5), 5.5);
    assert.equal(overCurrent(new Map([['Rotation', 9]]), null), null);
});
