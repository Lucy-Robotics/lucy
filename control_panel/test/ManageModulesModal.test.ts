import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { ManageModulesModal } from '../src/Components/ControlPage/ManageModulesModal.tsx';
import { addonModules, backendModules, robotModules } from '../src/Utils/manageModules.ts';

const ROBOTS = { active: 'inmoov_urdf', available: ['inmoov_urdf', 'so_arm101_urdf'], supported: ['inmoov_i2_urdf', 'inmoov_urdf', 'so_arm101_urdf'], names: { inmoov_i2_urdf: 'InMoov i2' } };

const box = (label: string) => [...document.querySelectorAll('label')].find((entry) => entry.textContent === label)!;
const codes = () => [...document.querySelectorAll('code')];
const command = () => codes()[1]?.firstChild?.textContent ?? null;

test('every supported robot has a box, ticked when installed', async () => {
    const view = await render(React.createElement(ManageModulesModal, { ...robotModules(ROBOTS, null), onClose: () => {} }));
    const ticked = ['InMoov i2', 'InMoov', 'SO-ARM101'].map((label) => box(label).querySelector('input')!.checked);
    assert.deepEqual(ticked, [false, true, true]);
    assert.equal(command(), null);
    await view.unmount();
});

test('ticking and unticking shows the lucy command to run', async () => {
    const view = await render(React.createElement(ManageModulesModal, { ...robotModules(ROBOTS, null), onClose: () => {} }));
    await act(async () => box('InMoov i2').click());
    await act(async () => box('SO-ARM101').click());
    assert.equal(command(), 'lucy add inmoov_i2_urdf\nlucy remove so_arm101_urdf');
    assert.match(document.body.textContent!, /Run this in your terminal\./);
    assert.doesNotMatch(document.body.textContent!, /restart/i);
    await view.unmount();
});

test('the running robot cannot be unticked', async () => {
    const view = await render(React.createElement(ManageModulesModal, { ...robotModules(ROBOTS, null), onClose: () => {} }));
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

test('the addons window lists the catalog addons and shows a description only on hover', async () => {
    const view = await render(React.createElement(ManageModulesModal, { ...addonModules(CATALOG), onClose: () => {} }));
    assert.deepEqual(['poses', 'teleop_leader'].map((label) => box(label).querySelector('input')!.checked), [true, false]);
    assert.match(document.body.textContent!, /MANAGE ADDONS[\s\S]*lucy list addons[\s\S]*Copy[\s\S]*poses/);
    assert.doesNotMatch(document.body.textContent!, /Leader-arm teleoperation|Tick the|appears here|lists every module/);
    await act(async () => box('teleop_leader').dispatchEvent(new window.MouseEvent('mouseover', { bubbles: true })));
    assert.ok(await waitFor(() => document.querySelector('.ant-tooltip')?.textContent === 'Leader-arm teleoperation'));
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

test('the prebuilt Lucy shows the robots and addons it comes with, locked', async () => {
    const catalog = {
        modules: [...CATALOG.modules, ...ROBOTS.supported.map((id) => ({ id, module_type: 'robot', description: '' }))],
        installed: [...CATALOG.installed, 'so_arm101_urdf'],
        addable: ['teleop_leader', 'inmoov_i2_urdf', 'inmoov_urdf'],
    };
    for (const [managed, comesWithLucy, toDownload] of [
        [robotModules({ ...ROBOTS, active: '', available: ['so_arm101_urdf'] }, catalog), 'SO-ARM101', 'InMoov'],
        [addonModules(catalog), 'poses', 'teleop_leader'],
    ] as const) {
        const view = await render(React.createElement(ManageModulesModal, { ...managed, onClose: () => {} }));
        const boxes = [comesWithLucy, toDownload].map((label) => box(label).querySelector('input')!);
        assert.deepEqual(boxes.map((input) => [input.checked, input.disabled]), [[true, true], [false, false]]);
        assert.equal(command(), null);
        await view.unmount();
    }
});

test('the prebuilt Lucy says how to get the backend it does not have', async () => {
    const view = await render(React.createElement(ManageModulesModal, {
        ...backendModules({ ...CATALOG, addable: ['teleop_leader'] }, 'emulator', ['emulator', 'hardware']), onClose: () => {},
    }));
    const boxes = ['Emulator', 'Hardware', 'Gazebo'].map((label) => box(label).querySelector('input')!);
    assert.deepEqual(boxes.map((input) => [input.checked, input.disabled]), [[true, true], [true, true], [false, true]]);
    assert.equal(command(), 'lucy install --dev');
    assert.match(document.body.textContent!, /Gazebo needs the source code/);
    await view.unmount();
});

test('the emulator stays built in when Lucy runs on it', () => {
    assert.match(backendModules(CATALOG, 'emulator', ['emulator']).locked!.emulator, /Built into Lucy core/);
});

for (const [kind, modules] of [
    ['robot', robotModules(ROBOTS, null)],
    ['backend', backendModules(CATALOG, 'hardware', ['emulator', 'hardware'])],
    ['addon', addonModules(CATALOG)],
] as const) {
    test(`the ${kind}s window opens with the lucy command that lists them`, async () => {
        const view = await render(React.createElement(ManageModulesModal, { ...modules, onClose: () => {} }));
        assert.match(document.body.textContent!, new RegExp(`MANAGE ${kind.toUpperCase()}S`));
        assert.deepEqual(codes().map((code) => code.firstChild!.textContent), [`lucy list ${kind}s`]);
        await view.unmount();
    });
}

test('clicking a lucy command copies it and says so', async () => {
    const copied: string[] = [];
    const execCommand = document.execCommand;
    document.execCommand = () => {
        copied.push(document.getSelection()!.toString());
        return true;
    };
    const view = await render(React.createElement(ManageModulesModal, { ...addonModules(CATALOG), onClose: () => {} }));
    const list = codes()[0].closest<HTMLElement>('[title="Click to copy"]')!;
    assert.match(list.textContent!, /lucy list addons.*Copy$/);
    await act(async () => codes()[0].click());
    assert.deepEqual(copied, ['lucy list addons']);
    assert.match(list.textContent!, /Copied$/);
    await view.unmount();
    document.execCommand = execCommand;
});
