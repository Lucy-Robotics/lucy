import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { fakeClipboard } from './fakeClipboard.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { ManageModulesModal } from '../src/Components/ControlPage/ManageModulesModal.tsx';
import { addonModules, backendModules, robotModules } from '../src/Utils/manageModules.ts';

const ROBOTS = { active: 'inmoov_urdf', available: ['inmoov_urdf', 'so_arm101_urdf'], supported: ['inmoov_i2_urdf', 'inmoov_urdf', 'so_arm101_urdf'], names: { inmoov_i2_urdf: 'InMoov i2' } };

const box = (label: string) => [...document.querySelectorAll('label')].find((entry) => entry.textContent === label)!;
const codes = () => [...document.querySelectorAll('code')];
const commands = () => codes().map((code) => code.firstChild!.textContent!);
const command = () => commands().find((text) => /^lucy (add|remove) /.test(text)) ?? null;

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
    assert.match(document.body.textContent!, /Run this in your terminal\./);
    assert.doesNotMatch(document.body.textContent!, /restart/i);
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

test('the emulator stays built in when Lucy runs on it', () => {
    assert.match(backendModules(CATALOG, 'emulator', ['emulator']).locked!.emulator, /Built into Lucy core/);
});

for (const [kind, modules, create] of [
    ['robot', robotModules(ROBOTS), ['lucy new robot my_arm']],
    ['backend', backendModules(CATALOG, 'hardware', ['emulator', 'hardware']), []],
    ['addon', addonModules(CATALOG), ['lucy new addon my_button']],
] as const) {
    test(`the ${kind}s window gives the lucy commands that list them and write your own`, async () => {
        const view = await render(React.createElement(ManageModulesModal, { ...modules, onClose: () => {} }));
        assert.match(document.body.textContent!, new RegExp(`MANAGE ${kind.toUpperCase()}S`));
        assert.deepEqual(commands(), [`lucy list ${kind}s`, ...create]);
        await view.unmount();
    });
}

const SIZES = {
    poses: { download: 0, disk: 0, tools: 0, shared: 0, shared_with: [] },
    teleop_leader: { download: 607_100_000, disk: 2_502_000_000, tools: 1_578_000_000, shared: 428_300_000, shared_with: ['gazebo', 'poses'] },
};
const hover = (label: string) => act(async () => box(label).dispatchEvent(new window.MouseEvent('mouseover', { bubbles: true })));

test('each module shows what it takes, with the download and what it shares on hover', async (t) => {
    t.mock.method(globalThis, 'fetch', async () => Response.json(SIZES));
    const view = await render(React.createElement(ManageModulesModal, { ...addonModules(CATALOG), onClose: () => {} }));
    assert.ok(await waitFor(() => box('teleop_leader').nextSibling?.textContent === '2.5 GB + tools'));
    assert.equal(box('poses').nextSibling?.textContent, '< 1 MB');
    await hover('teleop_leader');
    assert.ok(await waitFor(() => document.querySelector('.ant-tooltip')?.textContent
        === 'Leader-arm teleoperationDownload 607 MB, 2.5 GB on diskBuild tools 1.6 GB, once for all the modules Lucy compilesShares 428 MB with Gazebo, poses'));
    await view.unmount();
});

test('a module of unknown size shows none', async (t) => {
    t.mock.method(globalThis, 'fetch', async () => new Response('<!doctype html>'));
    const view = await render(React.createElement(ManageModulesModal, { ...addonModules(CATALOG), onClose: () => {} }));
    await act(async () => undefined);
    assert.deepEqual(['poses', 'teleop_leader'].map((label) => box(label).nextSibling), [null, null]);
    await view.unmount();
});

test('the sizes follow the installed modules', async (t) => {
    const asked = t.mock.method(globalThis, 'fetch', async () => Response.json(SIZES));
    const show = (installed: string[]) => React.createElement(ManageModulesModal, { ...addonModules({ ...CATALOG, installed }), onClose: () => {} });
    const view = await render(show(['poses']));
    await view.rerender(show(['poses']));
    assert.equal(asked.mock.callCount(), 1);
    await view.rerender(show(['poses', 'teleop_leader']));
    assert.equal(asked.mock.callCount(), 2);
    await view.unmount();
});

test('only the Copy button copies a lucy command, not a click on the command', async () => {
    const copied = fakeClipboard();
    const view = await render(React.createElement(ManageModulesModal, { ...addonModules(CATALOG), onClose: () => {} }));
    await act(async () => codes()[0].click());
    assert.deepEqual(copied, []);
    await act(async () => document.querySelector<HTMLElement>('[aria-label="Copy lucy list addons"]')!.click());
    assert.deepEqual(copied, ['lucy list addons']);
    await view.unmount();
});

const updateButton = () => [...document.querySelectorAll('button')].find((button) => button.textContent === 'Update');

test('with lucyd, Update makes the ticked changes and no command is shown', async () => {
    const asked: unknown[] = [];
    const updater = { isUpdating: false, running: null, problem: [], isDone: false, update: async (changes: unknown) => { asked.push(changes); } };
    const view = await render(React.createElement(ManageModulesModal, { ...robotModules(ROBOTS), updater, onClose: () => {} }));
    assert.ok(updateButton()!.disabled, 'nothing to change yet');
    await act(async () => box('InMoov i2').click());
    await act(async () => box('SO-ARM101').click());
    assert.equal(command(), null);
    await act(async () => updateButton()!.click());
    assert.deepEqual(asked, [{ add: ['inmoov_i2_urdf'], remove: ['so_arm101_urdf'] }]);
    await view.unmount();
});

test('Update waits while someone controls the robot, and the boxes while it runs', async () => {
    const updater = { isUpdating: false, running: null, problem: [], isDone: false, update: async () => undefined };
    const props = { ...robotModules(ROBOTS), updater, onClose: () => {} };
    const blocked = await render(React.createElement(ManageModulesModal, { ...props, blockedReason: 'Turn CONTROL off first' }));
    await act(async () => box('InMoov i2').click());
    assert.ok(updateButton()!.disabled);
    await blocked.unmount();
    const running = await render(React.createElement(ManageModulesModal, { ...props, updater: { ...updater, isUpdating: true } }));
    assert.ok(box('InMoov i2').querySelector('input')!.disabled);
    await running.unmount();
});

test('a failed update shows what the command printed', async () => {
    const updater = { isUpdating: false, running: null, problem: ['lucy: cannot remove video_stream: needed by device_camera'], isDone: false, update: async () => undefined };
    const view = await render(React.createElement(ManageModulesModal, { ...addonModules(CATALOG), updater, onClose: () => {} }));
    assert.match(document.querySelector('[role="alert"]')!.textContent!, /needed by device_camera/);
    await view.unmount();
});

test('a running update takes the place of the boxes and shows its steps, bars and last lines', async () => {
    const running = { add: ['inmoov_i2_urdf'], remove: ['robocar_urdf'], progress: { steps: [
        { label: 'Installing packages', status: 'ok' as const, fraction: 1, count: '', lines: [] },
        { label: 'Building the panel', status: 'run' as const, fraction: null, count: '', lines: ['transforming...'] },
        { label: 'Building', status: 'run' as const, fraction: 0.5, count: '42/84', lines: ['[42/84] foo.cpp'] },
        { label: 'Warming up', status: 'wait' as const, fraction: null, count: '', lines: [] },
    ], errors: [] } };
    const updater = { isUpdating: true, running, problem: [], isDone: false, update: async () => undefined };
    const view = await render(React.createElement(ManageModulesModal, { ...robotModules(ROBOTS), updater, onClose: () => {} }));
    assert.match(document.body.textContent!, /Adding InMoov i2\. Removing robocar_urdf1\/4 steps1Installing packages2Building the panel3Building42\/844Warming up[\s\S]*\[42\/84\] foo\.cpp/);
    const bars = [...document.querySelectorAll('[role="progressbar"]')].map((bar) => [bar.getAttribute('aria-label'), bar.getAttribute('aria-valuenow')]);
    assert.deepEqual(bars, [['Adding InMoov i2. Removing robocar_urdf', '38'], ['Building', '50']], 'no bar for a step that does not count');
    assert.equal(document.querySelectorAll('.anticon-spin').length, 1, 'only the Update button spins');
    assert.equal(document.querySelector('input[type="checkbox"]'), null);
    await view.unmount();
});

test('a module installed while the window is open is ticked, and the boxes the user touched stay as they are', async () => {
    const asked: unknown[] = [];
    const updater = { isUpdating: false, running: null, problem: [], isDone: false, update: async (changes: unknown) => { asked.push(changes); } };
    let install!: () => void;
    const view = await render(React.createElement(function Probe() {
        const [available, setAvailable] = React.useState(ROBOTS.available);
        install = () => setAvailable([...ROBOTS.available, 'inmoov_i2_urdf']);
        return React.createElement(ManageModulesModal, { ...robotModules({ ...ROBOTS, available }), updater, onClose: () => {} });
    }));
    await act(async () => install());
    assert.ok(box('InMoov i2').querySelector('input')!.checked);
    assert.ok(updateButton()!.disabled, 'nothing to change');
    await act(async () => box('SO-ARM101').click());
    await act(async () => updateButton()!.click());
    assert.deepEqual(asked, [{ add: [], remove: ['so_arm101_urdf'] }]);
    await view.unmount();
});
