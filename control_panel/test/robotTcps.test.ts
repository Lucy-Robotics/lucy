import './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { robotTcps } from '../src/Utils/robotTcps.ts';

const robotNode = (inside: string) => new window.DOMParser().parseFromString(`<robot name="r">${inside}</robot>`, 'text/xml').documentElement;

test('a robot declares one tool center point per tool', () => {
    assert.deepEqual(robotTcps(robotNode('<lucy_tcp name="left" link="left_tcp"/><link name="x"/><lucy_tcp link="right_tcp"/>')), [
        { name: 'left', link: 'left_tcp' },
        { name: 'right_tcp', link: 'right_tcp' },
    ]);
});

test('a robot without a tool center point, or with one on no link, has none', () => {
    assert.deepEqual(robotTcps(robotNode('<link name="tcp"/><lucy_tcp name="gripper"/>')), []);
    assert.deepEqual(robotTcps(null), []);
});
