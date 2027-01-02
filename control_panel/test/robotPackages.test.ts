import { test } from 'node:test';
import assert from 'node:assert/strict';
import { moduleNames, parseRobotList, robotChoices, robotLabel } from '../src/Utils/robotPackages.ts';

const list = (names?: unknown) => JSON.stringify({ active: 'inmoov_urdf', available: ['inmoov_urdf'], names });

test('the name sent by the running Lucy wins over the one the panel was built with', () => {
    assert.equal(robotLabel('marty_urdf', { marty_urdf: 'Marty 2' }), 'Marty 2');
    assert.equal(robotLabel('marty_urdf', {}), 'Built-in Marty');
});

test('a robot nobody names is shown by its package', () => {
    assert.equal(robotLabel('koch_urdf'), 'koch_urdf');
});

test('the robot list keeps the names it received', () => {
    assert.deepEqual(parseRobotList(list({ inmoov_urdf: 'InMoov' }))?.names, { inmoov_urdf: 'InMoov' });
});

test('missing or malformed names never reject the robot list', () => {
    for (const names of [undefined, null, 3, { inmoov_urdf: 3 }]) {
        assert.deepEqual(parseRobotList(list(names))?.names, {});
    }
});

test('a lucyd too old to send names gives none', () => {
    assert.deepEqual(moduleNames([{ id: 'inmoov_urdf' }, { id: 'marty_urdf', name: 'Marty' }]), { marty_urdf: 'Marty' });
});

test('a single robot is a choice only when others can be added', () => {
    const list = { active: 'marty_urdf', available: ['marty_urdf'], supported: [], names: {} };
    assert.equal(robotChoices(list), 0);
    assert.equal(robotChoices({ ...list, supported: ['inmoov_urdf'] }), 1);
    assert.equal(robotChoices({ ...list, available: ['marty_urdf', 'inmoov_urdf'] }), 2);
});
