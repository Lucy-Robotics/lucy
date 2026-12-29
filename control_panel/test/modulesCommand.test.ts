import { test } from 'node:test';
import assert from 'node:assert/strict';
import { moduleChanges, modulesCommand } from '../src/Utils/modulesCommand.ts';

const command = (wanted: string[]) => modulesCommand(moduleChanges(ROBOTS, new Set(wanted)));
const ROBOTS = { active: 'inmoov_urdf', available: ['inmoov_urdf', 'marty_urdf', 'so_arm101_urdf'], supported: ['inmoov_i2_urdf', 'inmoov_urdf', 'so_arm101_urdf'] };

test('no change gives no command', () => {
    assert.deepEqual(command(ROBOTS.available), []);
});

test('ticked robots are added and unticked ones removed, one command each', () => {
    assert.deepEqual(command(['inmoov_i2_urdf', 'inmoov_urdf', 'marty_urdf']), [
        'lucy add inmoov_i2_urdf',
        'lucy remove so_arm101_urdf',
    ]);
});

test('an installed robot Lucy does not support is never removed', () => {
    assert.deepEqual(command(['inmoov_urdf', 'so_arm101_urdf']), []);
});
