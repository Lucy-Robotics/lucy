import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { HARDWARE_CONFIG, HARDWARE_YAML, ROBOT_URDF } from './fixtures/backendReplies.ts';
import { describeRobot } from './describeRobot.ts';
import { RobotControlPanel } from '../src/Pages/RobotControlPanel.tsx';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '../src/contexts/PaginatedCategoriesContext.tsx';

const RUNNING = { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Running' };
const TWO_ROBOTS = { active: 'inmoov_urdf', available: ['inmoov_urdf', 'marty_urdf'], names: { marty_urdf: 'Marty' } };

const TWO_BOARDS_YAML = `
boards:
  head:
    controller: { name: head_controller }
  arm:
    controller: { name: arm_controller }
actuators:
  - { id: neck, board: head, urdf_joint: neck_joint, virtual_pin: 0 }
  - { id: elbow, board: arm, urdf_joint: elbow_joint, virtual_pin: 0 }
`;

async function renderRunningControlPage(services: Record<string, unknown> = {}) {
    const ros = fakeRosConnection({ services });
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

test('picking a robot asks the backend for it, and only the button clicked and a grey take control change until the robot is there', async () => {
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
        assert.ok(control().classList.contains('is-unavailable'), `${when}, take control is greyed`);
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
    assert.ok(!control().classList.contains('is-unavailable'));
    await page.unmount();
    await ros.setConnection('disconnected');
});

test('the joints tab opened is kept across a backend switch, and a robot with fewer tabs still shows its joints', async (t) => {
    let config = HARDWARE_CONFIG(TWO_BOARDS_YAML);
    const { ros, page, switcher } = await renderRunningControlPage({ '/config/get': () => config });
    t.after(async () => {
        await page.unmount();
        await ros.setConnection('disconnected');
    });
    const emulator = { ...RUNNING, backend: 'emulator', backends: ['emulator', 'hardware'] };
    const hardware = { ...emulator, backend: 'hardware' };
    const restart = async (status: typeof emulator) => {
        await ros.setConnection('disconnected');
        await ros.setConnection('connected');
        await ros.receive('/lucy/robots', { ...TWO_ROBOTS, active: status.robot });
        await ros.receive('/lucy/stack_status', status);
        await describeRobot(ROBOT_URDF);
        assert.ok(await waitFor(() => !page.container.querySelector('.switch-ring')));
    };
    await ros.receive('/lucy/stack_status', emulator);
    await describeRobot(ROBOT_URDF);
    const tabs = () => [...page.container.querySelectorAll<HTMLButtonElement>('.category-tab')];
    assert.ok(await waitFor(() => tabs().length === 2));
    await act(async () => tabs()[1].click());
    assert.match(page.container.textContent!, /elbow/);

    await act(async () => page.container.querySelector<HTMLButtonElement>('[aria-label="Backend: Emulator"]')!.click());
    await clickMenuItem('Hardware');
    await restart(hardware);
    assert.equal(tabs()[1].getAttribute('aria-selected'), 'true');

    await act(async () => switcher()!.click());
    await clickMenuItem('Marty');
    config = { ...HARDWARE_CONFIG(HARDWARE_YAML), robot_package: 'marty_urdf' };
    await restart({ ...hardware, robot: 'marty_urdf' });
    assert.equal(tabs().length, 0);
    assert.match(page.container.textContent!, /neck/);
});

test('a robot picked while the running stack is crashed is shown starting, not failed', async (t) => {
    const { ros, page, switcher } = await renderRunningControlPage();
    t.after(async () => {
        await page.unmount();
        await ros.setConnection('disconnected');
    });
    await ros.receive('/lucy/stack_status', { ...RUNNING, status: 'crashed', ready: false, label: 'Crashed' });
    await act(async () => switcher()!.click());
    await clickMenuItem('Marty');
    const assertStarting = (when: string) => {
        assert.match(page.container.textContent!, /Starting (Built-in )?Marty/, when);
        assert.doesNotMatch(page.container.textContent!, /did not start/, when);
        assert.equal(page.container.querySelector('[aria-label="Dismiss"]'), null, when);
    };
    await ros.receive('/lucy/stack_status', { ...RUNNING, status: 'stopping', ready: false, label: 'Stopping' });
    assertStarting('while the crashed stack stops');
    await ros.setConnection('disconnected');
    assertStarting('while the bridge is down');
});

for (const [menu, choice] of [['Robot', 'Marty'], ['Backend', 'Hardware']]) {
    test(`the ${menu} menu names what was picked and loads, also when the stack left had crashed`, async (t) => {
        const { ros, page } = await renderRunningControlPage();
        t.after(async () => {
            await page.unmount();
            await ros.setConnection('disconnected');
        });
        const crashed = { ...RUNNING, status: 'crashed', ready: false, label: 'Crashed', backend: 'emulator', backends: ['emulator', 'hardware'] };
        const button = () => page.container.querySelector<HTMLButtonElement>(`[aria-label^="${menu}: "]`)!;
        await ros.receive('/lucy/stack_status', crashed);
        await act(async () => button().click());
        await clickMenuItem(choice);
        await ros.receive('/lucy/stack_status', { ...crashed, status: 'stopping', label: 'Stopping' });
        assert.match(page.container.querySelector('.wait-notice')!.textContent!, /Starting/);
        assert.equal(button().textContent, choice);
        assert.ok(button().parentElement!.querySelector('.switch-ring'));
    });
}

test('the over-current warning still shows after a backend switch', async (t) => {
    const so101 = { ...RUNNING, robot: 'so_arm101_urdf', backend: 'emulator', backends: ['emulator', 'hardware'] };
    const services = { '/config/get': { ...HARDWARE_CONFIG(HARDWARE_YAML), robot_package: 'so_arm101_urdf' } };
    const { ros, page } = await renderRunningControlPage(services);
    t.after(async () => {
        await page.unmount();
        await ros.setConnection('disconnected');
    });
    const warning = () => page.container.querySelector('.power-draw-warning');
    const drawTooMuch = (bridge: typeof ros) => bridge.receiveMessage('/dynamic_joint_states', {
        joint_names: ['neck_joint'], interface_values: [{ interface_names: ['current'], values: [6] }],
    });
    await ros.receive('/lucy/stack_status', so101);
    await describeRobot(ROBOT_URDF);
    await act(async () => page.container.querySelector<HTMLButtonElement>('[aria-label="Backend: Emulator"]')!.click());
    await clickMenuItem('Hardware');
    await ros.setConnection('disconnected');
    // Reconnecting makes a new connection object: what stays subscribed to the old one hears nothing.
    const newBridge = fakeRosConnection({ services });
    await newBridge.setConnection('connected');
    await newBridge.receive('/lucy/stack_status', { ...so101, backend: 'hardware' });
    await describeRobot(ROBOT_URDF);
    assert.ok(await waitFor(() => !page.container.querySelector('.switch-ring')));
    await drawTooMuch(newBridge);
    assert.ok(await waitFor(() => !!warning()));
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

test('a browser that lucyd refuses, as on a phone, shows the dot of a new module from the list of the launcher', async () => {
    localStorage.setItem('lucy_seen_modules', JSON.stringify(['core', 'inmoov_urdf']));
    const { ros, page, switcher } = await renderRunningControlPage();
    const hasDot = () => switcher()!.parentElement!.querySelector('.new-dot') !== null;
    await ros.receive('/lucy/modules', JSON.stringify({ modules: [], installed: ['core', 'inmoov_urdf', 'marty_urdf'] }));
    const isNew = await waitFor(hasDot);
    await page.unmount();
    await ros.setConnection('disconnected');
    localStorage.removeItem('lucy_seen_modules');
    assert.ok(isNew);
});
