import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { RobotControlPanel } from '../src/Pages/RobotControlPanel.tsx';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '../src/contexts/PaginatedCategoriesContext.tsx';

const RUNNING = { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Running' };
const TWO_ROBOTS = { active: 'inmoov_urdf', available: ['inmoov_urdf', 'marty_urdf'], names: { marty_urdf: 'Marty' } };

async function renderRunningControlPage() {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotControlPanel)))));
    await ros.receive('/lucy/stack_status', RUNNING);
    await ros.receive('/lucy/robots', TWO_ROBOTS);
    const switcher = () => page.container.querySelector<HTMLButtonElement>('.robot-menu-btn');
    await waitFor(() => !!switcher());
    return { ros, page, switcher };
}

const clickMenuItem = async (label: string) => {
    await waitFor(() => !!document.querySelector('.ant-dropdown-menu'));
    const item = [...document.querySelectorAll('.ant-dropdown-menu-item')].find((entry) => entry.textContent === label);
    await act(async () => (item as HTMLElement).click());
};

test('the switcher is free while nobody controls and locks while another client does', async () => {
    const { ros, page, switcher } = await renderRunningControlPage();
    assert.equal(switcher()!.disabled, false);

    await ros.receive('/lucy/active_client', 'another-panel');
    assert.equal(switcher()!.disabled, true);

    await ros.receive('/lucy/active_client', '');
    assert.equal(switcher()!.disabled, false);
    await page.unmount();
    await ros.setConnection('disconnected');
});

test('picking a robot asks the backend for it, and the page no longer shows the robot being left', async () => {
    const { ros, page, switcher } = await renderRunningControlPage();
    await act(async () => switcher()!.click());
    await clickMenuItem('Marty');

    assert.deepEqual(ros.published('/lucy/select_robot'), ['marty_urdf']);
    assert.equal(switcher()!.textContent, 'Marty');
    assert.equal(switcher()!.disabled, true);
    assert.equal(page.container.querySelector('.wait-notice')!.textContent, 'Starting Marty');
    assert.ok(page.container.querySelector('.joint-skeleton'));
    assert.doesNotMatch(page.container.textContent!, /neck/);
    await page.unmount();
    await ros.setConnection('disconnected');
});

test('picking hardware switches at once', async () => {
    const { ros, page } = await renderRunningControlPage();
    await ros.receive('/lucy/stack_status', { ...RUNNING, backend: 'emulator', backends: ['emulator', 'hardware'] });
    const backendButton = () => page.container.querySelector<HTMLButtonElement>('[aria-label="Backend: Emulator"]');
    await waitFor(() => !!backendButton());
    await act(async () => backendButton()!.click());
    await clickMenuItem('Hardware');
    assert.deepEqual(ros.published('/lucy/select_backend'), ['hardware']);
    await page.unmount();
    await ros.setConnection('disconnected');
});

test('a backend switch never leaves the robot without a name once the bridge drops', async () => {
    const { ros, page } = await renderRunningControlPage();
    await ros.receive('/lucy/stack_status', { ...RUNNING, backend: 'emulator', backends: ['emulator', 'hardware'] });
    const backendButton = () => page.container.querySelector<HTMLButtonElement>('[aria-label="Backend: Emulator"]');
    await waitFor(() => !!backendButton());
    await act(async () => backendButton()!.click());
    await clickMenuItem('Hardware');
    await ros.setConnection('disconnected');
    const notice = page.container.querySelector('.wait-notice')!.textContent;
    await page.unmount();
    assert.equal(notice, 'Starting Lucy');
});

test('the Addons button at the bottom of the rail shows once the module list is known and opens the window', async () => {
    const { ros, page } = await renderRunningControlPage();
    const addons = () => page.container.querySelector<HTMLButtonElement>('.command-rail [aria-label="Manage addons"]');
    await waitFor(() => !addons());
    assert.equal(addons(), null);
    await ros.receive('/lucy/modules', JSON.stringify({ modules: [{ id: 'poses', module_type: 'addon', description: '' }], installed: ['core'] }));
    await waitFor(() => !!addons());
    await act(async () => addons()!.click());
    assert.match(document.body.textContent!, /MANAGE ADDONS/);
    await page.unmount();
    await ros.setConnection('disconnected');
});
