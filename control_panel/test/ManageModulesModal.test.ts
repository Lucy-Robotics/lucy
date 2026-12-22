import './withoutMessageChannel.ts';
import { act, render } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { ManageModulesModal } from '../src/Components/ControlPage/ManageModulesModal.tsx';
import { addonModules, backendModules, robotModules } from '../src/Utils/manageModules.ts';
import { LaunchToolbar } from '../src/Components/ControlPage/LaunchToolbar.tsx';

const ROBOTS = { active: 'inmoov_urdf', available: ['inmoov_urdf', 'so_arm101_urdf'], supported: ['inmoov_i2_urdf', 'inmoov_urdf', 'so_arm101_urdf'] };

const box = (label: string) => [...document.querySelectorAll('label')].find((entry) => entry.textContent === label)!;
const command = () => document.querySelector('code')?.textContent ?? null;

test('every supported robot has a box, ticked when installed', async () => {
    const view = await render(React.createElement(ManageModulesModal, { ...robotModules(ROBOTS), onClose: () => {} }));
    const ticked = ['InMoov i2', 'InMoov', 'SO-ARM101'].map((label) => box(label).querySelector('input')!.checked);
    assert.deepEqual(ticked, [false, true, true]);
    assert.equal(command(), null);
    await view.unmount();
});

test('ticking and unticking shows the lucy command to run', async () => {
    const view = await render(React.createElement(ManageModulesModal, { ...robotModules(ROBOTS), onClose: () => {} }));
    await act(async () => box('InMoov i2').click());
    await act(async () => box('SO-ARM101').click());
    assert.equal(command(), 'lucy add inmoov_i2_urdf\nlucy remove so_arm101_urdf');
    assert.match(document.body.textContent!, /restart Lucy/);
    await view.unmount();
});

test('the running robot cannot be unticked', async () => {
    const view = await render(React.createElement(ManageModulesModal, { ...robotModules(ROBOTS), onClose: () => {} }));
    await act(async () => box('InMoov').click());
    assert.ok(box('InMoov').querySelector('input')!.disabled);
    assert.equal(command(), null);
    await view.unmount();
});

const CATALOG = {
    modules: [
        { id: 'gazebo', module_type: 'backend', description: 'Gazebo backend' },
        { id: 'hardware', module_type: 'backend', description: '' },
        { id: 'poses', module_type: 'addon', description: '' },
        { id: 'teleop_leader', module_type: 'addon', description: 'Leader-arm teleoperation' },
    ],
    installed: ['core', 'hardware', 'poses'],
};

test('the addons window lists the catalog addons with their description', async () => {
    const view = await render(React.createElement(ManageModulesModal, { ...addonModules(CATALOG), onClose: () => {} }));
    assert.deepEqual(['poses', 'teleop_leader'].map((label) => box(label).querySelector('input')!.checked), [true, false]);
    assert.match(document.body.textContent!, /MANAGE ADDONS[\s\S]*Leader-arm teleoperation[\s\S]*lucy list/);
    await act(async () => box('teleop_leader').click());
    await act(async () => box('poses').click());
    assert.equal(command(), 'lucy add teleop_leader\nlucy remove poses');
    await view.unmount();
});

test('the built-in and the running backends cannot be unticked', async () => {
    const view = await render(React.createElement(ManageModulesModal, {
        ...backendModules(CATALOG, 'hardware', ['emulator', 'hardware']), onClose: () => {},
    }));
    const boxes = ['Emulator', 'Gazebo', 'Hardware'].map((label) => box(label).querySelector('input')!);
    assert.deepEqual(boxes.map((input) => [input.checked, input.disabled]), [[true, true], [false, false], [true, true]]);
    await act(async () => box('Gazebo').click());
    assert.equal(command(), 'lucy add gazebo');
    await view.unmount();
});

test('the emulator stays built in when Lucy runs on it', () => {
    assert.match(backendModules(CATALOG, 'emulator', ['emulator']).locked!.emulator, /Built into Lucy core/);
});

test('the Addons button shows once the module list is known and opens the window', async () => {
    const opened: string[] = [];
    const toolbar = (manageAddons?: () => void) => React.createElement(LaunchToolbar, { robotSwitchBlocked: null, legacy: null, manageAddons });
    const view = await render(toolbar());
    assert.equal(view.container.querySelector('button'), null);
    await view.unmount();
    const ready = await render(toolbar(() => opened.push('addons')));
    await act(async () => ready.container.querySelector('button')!.click());
    assert.deepEqual(opened, ['addons']);
    await ready.unmount();
});
