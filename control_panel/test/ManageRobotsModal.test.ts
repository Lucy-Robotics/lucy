import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { ManageRobotsModal } from '../src/Components/ControlPage/ManageRobotsModal.tsx';
import type { ModuleSizes } from '../src/Utils/moduleSizes.ts';
import type { RobotAndBackend } from '../src/Utils/robotBackends.ts';

const SIZE = { download: 0, disk: 0, tools: 0, shared: 0, shared_with: [] };
const READY = { ...SIZE, missing: [] };
const SIZES: ModuleSizes = {
    emulator: { ...SIZE, robots: { so_arm101_urdf: READY, inmoov_urdf: READY, inmoov_i2_urdf: { ...SIZE, disk: 7_000_000, missing: ['inmoov_i2_urdf'] } } },
    gazebo: { ...SIZE, robots: { so_arm101_urdf: READY, inmoov_urdf: null, inmoov_i2_urdf: { ...SIZE, missing: ['inmoov_i2_urdf'] } } },
    hardware: { ...SIZE, robots: { so_arm101_urdf: READY, inmoov_urdf: { ...SIZE, missing: ['rp2040'] } } },
    mujoco: { ...SIZE, robots: { so_arm101_urdf: READY, inmoov_urdf: READY } },
};
const ROBOTS = { active: 'so_arm101_urdf', available: ['inmoov_urdf', 'so_arm101_urdf'], supported: ['inmoov_i2_urdf', 'inmoov_urdf', 'so_arm101_urdf'], names: { inmoov_i2_urdf: 'InMoov i2' } };
const PROPS = {
    robots: ROBOTS, running: { robot: 'so_arm101_urdf', backend: 'emulator' }, shown: 'so_arm101_urdf', asked: null, blockedReason: null,
    installed: { robots: ROBOTS.available, backends: ['emulator', 'gazebo', 'hardware', 'mujoco'], sizes: SIZES, tags: { emulator: ['robot', 'no-physics'] } }, onInstall: () => {}, onClose: () => {},
};
const DONE = { isUpdating: false, running: null, problem: [], isDone: true, update: async () => undefined };

const show = (props: Partial<React.ComponentProps<typeof ManageRobotsModal>> = {}) => render(React.createElement(ManageRobotsModal, { ...PROPS, ...props }));
const row = (backend: string) => document.querySelector<HTMLElement>(`[data-backend="${backend}"]`)!;
const named = (label: string) => [...document.querySelectorAll<HTMLElement>('button')].find((button) => (button.getAttribute('aria-label') ?? button.textContent!.trim()) === label);
const press = (label: string) => act(async () => named(label)!.click());

test('each backend says how it stands for the chosen robot', async () => {
    const view = await show();
    const states = () => ['emulator', 'gazebo', 'mujoco', 'hardware'].map((backend) => row(backend).textContent);
    assert.deepEqual(states(), ['Emulator (no physics)Running', 'GazeboReady', 'MuJoCoReady', 'HardwareReady']);
    await press('InMoov');
    assert.deepEqual(states(), ['Emulator (no physics)Ready', 'GazeboNot supported', 'MuJoCoReady', 'Hardware< 1 MBInstall']);
    await act(async () => row('gazebo').querySelector('[tabindex]')!.dispatchEvent(new window.MouseEvent('click', { bubbles: true })));
    await act(async () => row('gazebo').querySelector('[tabindex]')!.dispatchEvent(new window.MouseEvent('mouseover', { bubbles: true })));
    assert.ok(await waitFor(() => document.querySelector('.ant-tooltip')?.textContent === 'No Gazebo files for this robot'));
    await view.unmount();
});

test('the robots that are not installed stay out of the way until they are asked for', async () => {
    const view = await show();
    assert.equal(named('InMoov i2'), undefined);
    await press('Other robots');
    await press('InMoov i2');
    assert.equal(row('emulator').textContent, 'Emulator (no physics)7 MBInstall');
    await view.unmount();
});

test('Install asks for what the robot and the backend miss', async () => {
    const asked: [RobotAndBackend, string[]][] = [];
    const view = await show({ updater: { ...DONE, isDone: false }, onInstall: (pair, missing) => asked.push([pair, missing]) });
    await press('InMoov');
    await press('Install Hardware');
    assert.deepEqual(asked, [[{ robot: 'inmoov_urdf', backend: 'hardware' }, ['rp2040']]]);
    await view.unmount();
});

test('removing a backend first names the other robots that lose it', async () => {
    const changes: unknown[] = [];
    const view = await show({ updater: { ...DONE, update: async (change) => { changes.push(change); } } });
    await press('Remove MuJoCo');
    assert.ok(await waitFor(() => /Used by InMoov too/.test(document.querySelector('.ant-popover')?.textContent ?? '')));
    assert.deepEqual(changes, []);
    await press('Remove');
    assert.deepEqual(changes, [{ add: [], remove: ['mujoco'] }]);
    await view.unmount();
});

test('without lucyd, as on a phone, the window gives the command to run', async () => {
    const view = await show();
    await press('InMoov');
    await press('Install Hardware');
    assert.match(document.body.textContent!, /lucy add rp2040[\s\S]*Run this in your terminal/);
    await view.unmount();
});

test('once installed, a simulator can be started from the window, never the real robot', async () => {
    const started: RobotAndBackend[] = [];
    const inMujoco = { robot: 'inmoov_urdf', backend: 'mujoco' };
    const view = await show({ updater: DONE, asked: inMujoco, onStart: (pair) => started.push(pair) });
    await press('Start InMoov on MuJoCo');
    assert.deepEqual(started, [inMujoco]);
    await view.unmount();
    const real = await show({ updater: DONE, asked: { robot: 'so_arm101_urdf', backend: 'hardware' }, onStart: (pair) => started.push(pair) });
    assert.equal(row('hardware').textContent, 'HardwareReady');
    await real.unmount();
});

test('an install that failed says why and offers no start', async () => {
    const view = await show({ updater: { ...DONE, isDone: false, problem: ['Building ROS packages failed'] }, asked: { robot: 'so_arm101_urdf', backend: 'mujoco' }, onStart: () => {} });
    assert.equal(document.querySelector('[role="alert"]')!.textContent, 'Building ROS packages failed');
    assert.equal(row('mujoco').textContent, 'MuJoCoReady');
    await view.unmount();
});

test('nothing can change while someone controls the robot', async () => {
    const view = await show({ updater: { ...DONE, isDone: false }, blockedReason: 'Turn CONTROL off first' });
    await press('InMoov');
    assert.deepEqual(['Install Hardware', 'Remove MuJoCo', 'Remove InMoov'].map((label) => (named(label) as HTMLButtonElement).disabled), [true, true, true]);
    await view.unmount();
});

test('a robot can be removed, except the one that runs and the ones you made', async () => {
    const changes: unknown[] = [];
    const robots = { ...ROBOTS, available: [...ROBOTS.available, 'my_arm'], names: { ...ROBOTS.names, my_arm: 'My Arm' } };
    const view = await show({ robots, updater: { ...DONE, update: async (change) => { changes.push(change); } } });
    assert.equal(named('Remove SO-ARM101'), undefined);
    await press('My Arm');
    assert.equal(named('Remove My Arm'), undefined);
    await press('InMoov');
    await press('Remove InMoov');
    assert.ok(await waitFor(() => !!named('Remove')));
    await press('Remove');
    assert.deepEqual(changes, [{ add: [], remove: ['inmoov_urdf'] }]);
    await view.unmount();
});
