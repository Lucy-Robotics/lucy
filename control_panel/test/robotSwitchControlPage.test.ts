import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { ROBOT_URDF } from './fixtures/backendReplies.ts';
import { describeRobot } from './describeRobot.ts';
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
    await waitFor(() => !!switcher() && /neck/.test(page.container.textContent!));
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

test('picking a robot asks the backend for it, and only the button clicked changes until the robot is there', async () => {
    const { ros, page, switcher } = await renderRunningControlPage();
    await act(async () => switcher()!.click());
    await clickMenuItem('Marty');

    assert.deepEqual(ros.published('/lucy/select_robot'), ['marty_urdf']);
    assert.equal(switcher()!.textContent, 'Marty');
    assert.equal(switcher()!.disabled, true);
    const button = switcher();
    const control = () => page.container.querySelector<HTMLButtonElement>('[aria-label="Control Robot"]')!;
    const assertUnchanged = (when: string) => {
        assert.equal(switcher(), button, `${when}, the button is the same one`);
        assert.equal(button!.textContent, 'Marty', when);
        assert.equal(page.container.querySelectorAll('.switch-ring').length, 1, when);
        assert.equal(button!.parentElement!.querySelectorAll('.switch-ring').length, 1, when);
        assert.equal(page.container.querySelector('.joint-skeleton, .wait-notice, .menu-placeholder, .lucy-loader'), null, when);
        assert.match(page.container.textContent!, /neck/, when);
        assert.equal(control().disabled, true, when);
        assert.ok(!control().classList.contains('is-unavailable'), `${when}, take control is not greyed`);
    };
    assertUnchanged('after the click');
    await ros.setConnection('disconnected');
    assertUnchanged('while the bridge is down');
    await ros.setConnection('connected');
    assertUnchanged('once the bridge is back');
    await ros.receive('/lucy/robots', { ...TWO_ROBOTS, active: 'marty_urdf' });
    await ros.receive('/lucy/stack_status', { ...RUNNING, robot: 'marty_urdf' });
    assertUnchanged('while the 3D model is not there');
    await describeRobot(ROBOT_URDF);
    assert.ok(await waitFor(() => !page.container.querySelector('.switch-ring')));
    assert.equal(page.container.querySelector('.joint-skeleton, .wait-notice'), null);
    assert.equal(control().disabled, false);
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

test('a backend switch says what it waits for once the bridge drops, with no notice on screen', async () => {
    const { ros, page } = await renderRunningControlPage();
    await ros.receive('/lucy/stack_status', { ...RUNNING, backend: 'emulator', backends: ['emulator', 'hardware'] });
    const backendButton = () => page.container.querySelector<HTMLButtonElement>('[aria-label="Backend: Emulator"]');
    await waitFor(() => !!backendButton());
    await act(async () => backendButton()!.click());
    await clickMenuItem('Hardware');
    await ros.setConnection('disconnected');
    const spoken = page.container.querySelector('.visually-hidden[role="status"]')?.textContent;
    const notice = page.container.querySelector('.wait-notice');
    await page.unmount();
    assert.equal(spoken, 'Switching to Hardware');
    assert.equal(notice, null);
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
