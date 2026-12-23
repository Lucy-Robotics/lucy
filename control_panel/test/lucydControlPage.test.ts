import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { fakeLucyd } from './fakeLucyd.ts';
import { STOPPED_KEY, StopLucyButton } from '../src/Components/StopLucyButton.tsx';
import { RobotControlPanel } from '../src/Pages/RobotControlPanel.tsx';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '../src/contexts/PaginatedCategoriesContext.tsx';
import { RobotInstancesProvider } from '../src/contexts/RobotInstancesContext.tsx';

async function renderPage(backends = ['emulator', 'hardware', 'simulation']) {
    const ros = fakeRosConnection();
    ros.bridge.connect = (async () => undefined) as typeof ros.bridge.connect;
    ros.bridge.disconnect = () => undefined;
    await ros.setConnection('disconnected');
    const lucyd = fakeLucyd(backends);
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null,
            React.createElement(RobotInstancesProvider, null, React.createElement(StopLucyButton, { isConnected: false }), React.createElement(RobotControlPanel))))));
    const button = (label: string) => page.container.querySelector<HTMLButtonElement>(`[aria-label^="${label}: "]`);
    const pick = async (menu: string, choice: string) => {
        await waitFor(() => !!button(menu) && !button(menu)!.disabled);
        await act(async () => button(menu)!.click());
        const item = () => [...document.querySelectorAll<HTMLElement>('.ant-dropdown:not(.ant-dropdown-hidden) .ant-dropdown-menu-item')]
            .find((entry) => entry.textContent === choice);
        assert.ok(await waitFor(() => !!item()), `${choice} is in the ${menu} menu`);
        await act(async () => item()!.click());
    };
    const close = async () => {
        await page.unmount();
        await ros.setConnection('disconnected');
        lucyd.restore();
        document.body.innerHTML = '';
    };
    const text = () => page.container.textContent!;
    return { ros, lucyd, button, pick, close, text };
}

test('with no robot running, the page offers the menus and picking a robot starts it', async () => {
    const { lucyd, button, pick, close, text } = await renderPage();
    assert.ok(await waitFor(() => !!button('Robot')));
    assert.doesNotMatch(text(), /LUCY IS STARTING/);
    assert.equal(button('Backend')!.textContent, 'Emulator');

    await pick('Robot', 'InMoov');
    assert.deepEqual(lucyd.commands(), ['start lucy.emulator@inmoov_urdf']);
    assert.match(text(), /ROBOT: INMOOV/);
    await close();
});

test('with no robot running, picking a backend starts nothing until a robot is picked', async () => {
    const { lucyd, button, pick, close } = await renderPage();
    await pick('Backend', 'Simulation');
    assert.deepEqual(lucyd.commands(), []);
    assert.equal(button('Backend')!.textContent, 'Simulation');
    await pick('Robot', 'Marty');
    assert.deepEqual(lucyd.commands(), ['start lucy.simulation@marty_urdf']);
    await close();
});

test('hardware is not preselected while another backend is installed', async () => {
    const { button, close } = await renderPage(['hardware', 'simulation']);
    assert.ok(await waitFor(() => !!button('Backend')));
    assert.equal(button('Backend')!.textContent, 'Simulation');
    await close();
});

async function renderRunningInMoov() {
    const rig = await renderPage();
    await rig.lucyd.setUnit('lucy.emulator@inmoov_urdf', 'active');
    await rig.ros.setConnection('connected');
    assert.ok(await waitFor(() => rig.button('Robot')?.textContent === 'InMoov'));
    return rig;
}

test('switching robot stops the running one, and starts the new one once it is down, across the disconnection', async () => {
    const { ros, lucyd, button, pick, close, text } = await renderRunningInMoov();
    await pick('Robot', 'Marty');
    assert.deepEqual(lucyd.commands(), ['stop lucy.emulator@inmoov_urdf']);

    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'deactivating', 'stop');
    await ros.setConnection('disconnected');
    assert.equal(lucyd.commands().length, 1);
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    assert.deepEqual(lucyd.commands().slice(1), ['start lucy.emulator@marty_urdf']);
    assert.match(text(), /ROBOT: MARTY/);

    await lucyd.setUnit('lucy.emulator@marty_urdf', 'active');
    await ros.setConnection('connected');
    assert.ok(await waitFor(() => button('Robot')?.textContent === 'Marty'));
    await close();
});

test('switching backend keeps the robot', async () => {
    const { lucyd, pick, close } = await renderRunningInMoov();
    await pick('Backend', 'Simulation');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    assert.deepEqual(lucyd.commands(), ['stop lucy.emulator@inmoov_urdf', 'start lucy.simulation@inmoov_urdf']);
    await close();
});

test('the menus are locked while another client controls the robot', async () => {
    const { ros, button, close } = await renderRunningInMoov();
    await ros.receive('/lucy/active_client', 'another-panel');
    assert.equal(button('Robot')!.disabled, true);
    assert.equal(button('Backend')!.disabled, true);
    await ros.receive('/lucy/active_client', '');
    await close();
});

const dismiss = () => act(async () => {
    [...document.querySelectorAll('button')].find((entry) => entry.textContent === 'Dismiss')!.click();
});

test('a start lucyd refuses is reported, and dismissing it brings the menus back', async () => {
    const { lucyd, button, pick, close, text } = await renderPage();
    lucyd.refuseStarts('no such device');
    await pick('Robot', 'Marty');
    assert.ok(await waitFor(() => /no such device/.test(text())));
    await dismiss();
    assert.ok(button('Robot'));
    await close();
});

test('a robot whose start fails is reported, and dismissing it brings the menus back', async () => {
    const { lucyd, button, pick, close, text } = await renderPage();
    await pick('Robot', 'Marty');
    await lucyd.setUnit('lucy.emulator@marty_urdf', 'activating', 'start');
    await lucyd.setUnit('lucy.emulator@marty_urdf', 'failed');
    assert.ok(await waitFor(() => /Lucy crashed \(lucy\.emulator@marty_urdf\)/.test(text())));
    await dismiss();
    assert.ok(button('Robot'));
    await close();
});

test('a robot whose start failed can be started again while its API is still up', async () => {
    const { ros, lucyd, pick, close, text } = await renderPage();
    await pick('Robot', 'Marty');
    await lucyd.setUnit('lucy.emulator@marty_urdf', 'activating', 'start');
    await ros.setConnection('connected');
    await lucyd.setUnit('lucy.emulator@marty_urdf', 'failed');
    assert.ok(await waitFor(() => /Lucy crashed/.test(text())));
    await dismiss();
    await pick('Robot', 'Marty');
    assert.deepEqual(lucyd.commands(), ['start lucy.emulator@marty_urdf', 'start lucy.emulator@marty_urdf']);
    await close();
});

const box = (label: string) => [...document.querySelectorAll<HTMLLabelElement>('label')]
    .find((entry) => entry.textContent === label)?.querySelector('input');

test('with no robot running, the installed backends and addons can be managed', async () => {
    const { pick, close } = await renderPage(['emulator', 'simulation']);
    await pick('Backend', 'Manage backends…');
    assert.ok(await waitFor(() => box('Gazebo')?.checked === true));
    assert.equal(box('Emulator')!.checked, true);
    assert.equal(box('Hardware')!.checked, false);
    assert.equal(box('Simulation'), undefined);
    assert.ok(document.querySelector('[aria-label="Manage addons"]'));
    await close();
});

test('the backend Lucy runs on cannot be removed', async () => {
    const { pick, close } = await renderRunningInMoov();
    await pick('Backend', 'Manage backends…');
    assert.ok(await waitFor(() => box('Emulator')?.disabled === true));
    assert.equal(box('Gazebo')!.disabled, false);
    await close();
});

test('Stop Lucy stops the robot, then the panel, through lucyd', async () => {
    const { lucyd, close } = await renderRunningInMoov();
    await act(async () => document.querySelector<HTMLButtonElement>('[aria-label="Stop Lucy"]')!.click());
    assert.deepEqual(lucyd.commands(), [
        'stop lucy.emulator@inmoov_urdf', 'stop control_panel.session', 'stop control_panel.dev',
    ]);
    assert.equal(sessionStorage.getItem(STOPPED_KEY), '1');
    sessionStorage.removeItem(STOPPED_KEY);
    await close();
});
