import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describeRobot } from './describeRobot.ts';
import { fakeLucyd } from './fakeLucyd.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { HARDWARE_CONFIG } from './fixtures/backendReplies.ts';
import { ROUTES } from '../src/Constants/routes.ts';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { RobotInstancesProvider } from '../src/contexts/RobotInstancesContext.tsx';
import { SwitchHoldProvider, useShareSwitchHold } from '../src/contexts/SwitchHoldContext.tsx';
import { Navigation } from '../src/Components/Navigation.tsx';
import ConfigurationTabs from '../src/features/hardwareConfiguration/ConfigurationTabs.tsx';

const urdf = (plugin: string) => `<robot name="arm"><ros2_control><hardware><plugin>${plugin}</plugin></hardware></ros2_control></robot>`;
const EMULATOR = urdf('lucy_emulator_control/EmulatorSystem');
const GAZEBO = urdf('gz_ros2_control/GazeboSimSystem');
const MUJOCO = urdf('lucy_ros2_control_hardware/LucySystemHardware').replace('</robot>', '<lucy_capabilities simulated="true"/></robot>');
const REAL = urdf('lucy_ros2_control_hardware/LucySystemHardware');

async function open(description: string, units: readonly string[], state?: { calibrate: string }, services: Record<string, unknown> = {}) {
    const lucyd = fakeLucyd(['emulator', 'hardware']);
    const ros = fakeRosConnection({ services });
    const page = await render(React.createElement(MemoryRouter, { initialEntries: [{ pathname: ROUTES.robotConfiguration, state }] },
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotInstancesProvider, null,
            React.createElement(Navigation),
            React.createElement(Routes, null,
                React.createElement(Route, { path: ROUTES.control, element: React.createElement('output', { 'data-testid': 'control' }) }),
                React.createElement(Route, { path: ROUTES.robotConfiguration, element: React.createElement(ConfigurationTabs) }))))));
    for (const unit of units) await lucyd.setUnit(`${unit}@inmoov_urdf`, 'active');
    await ros.setConnection('connected');
    await describeRobot(description);
    const teaser = () => page.container.querySelector('[data-testid=calibration-teaser-message]')?.textContent;
    const manual = () => [...page.container.querySelectorAll('button')].find((entry) => /manual configuration/i.test(entry.textContent ?? ''));
    const link = () => page.container.querySelector(`nav a[href="${ROUTES.robotConfiguration}"]`);
    const control = () => page.container.querySelector('[data-testid=control]');
    const close = async () => {
        await page.unmount();
        await describeRobot(null);
        await ros.setConnection('disconnected');
        lucyd.restore();
    };
    return { teaser, manual, link, control, close };
}

test('Calibrate on Gazebo says how to get the wizard, and still leads to the manual page', async () => {
    const { teaser, manual, close } = await open(GAZEBO, ['lucy.gazebo'], { calibrate: 'leader' });
    assert.ok(await waitFor(() => /restart the stack on the Hardware backend/.test(teaser() ?? '')));
    await act(async () => manual()!.click());
    assert.ok(await waitFor(() => !teaser()));
    await close();
});

test('Calibrate on the emulator offers no manual configuration', async () => {
    const { teaser, manual, close } = await open(EMULATOR, ['lucy.emulator'], { calibrate: 'leader' });
    assert.ok(await waitFor(() => /restart the stack on the Hardware backend/.test(teaser() ?? '')));
    assert.equal(manual(), undefined);
    await close();
});

for (const [backend, description] of [['the emulator', EMULATOR], ['MuJoCo', MUJOCO]]) {
    test(`${backend} has no configuration: its button goes away and its page leads to the control page`, async () => {
        const { link, control, close } = await open(description, []);
        assert.ok(await waitFor(() => control() !== null));
        assert.equal(link(), null);
        await close();
    });
}

for (const [backend, description] of [['Gazebo', GAZEBO], ['real hardware', REAL]]) {
    test(`${backend} keeps the configuration button and page`, async () => {
        const { link, control, close } = await open(description, []);
        await act(async () => new Promise((resolve) => setTimeout(resolve, 300)));
        assert.ok(link());
        assert.equal(control(), null);
        await close();
    });
}

for (const [answer, backend, robot] of [
    ['a real robot instead of the emulated one', 'emulator', 'inmoov_urdf'],
    ['another real robot', 'hardware', 'marty_urdf'],
]) {
    test(`no configuration when lucy_api answers for ${answer}`, async () => {
        const { link, control, close } = await open(REAL, [`lucy.${backend}`], undefined, { '/config/get': { ...HARDWARE_CONFIG(), robot_package: robot } });
        const isLeft = await waitFor(() => control() !== null);
        const hasLink = link() !== null;
        await close();
        assert.deepEqual({ isLeft, hasLink }, { isLeft: true, hasLink: false });
    });
}

test('the configuration button waits for the robot to be loaded, and goes away during a switch', async () => {
    const ros = fakeRosConnection();
    let setHeld: (isHeld: boolean) => void;
    const Holder = () => {
        const [isHeld, set] = React.useState(false);
        setHeld = set;
        useShareSwitchHold(isHeld);
        return null;
    };
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(ActiveHardwareRosProvider, null,
        React.createElement(SwitchHoldProvider, null, React.createElement(Navigation), React.createElement(Holder)))));
    const link = () => page.container.querySelector(`nav a[href="${ROUTES.robotConfiguration}"]`);
    assert.equal(link(), null, 'not connected');
    await ros.setConnection('connected');
    assert.equal(link(), null, 'connected, robot still loading');
    await describeRobot(REAL);
    assert.ok(link());
    await act(async () => setHeld(true));
    assert.equal(link(), null, 'switching, the robot being left still described');
    await act(async () => setHeld(false));
    assert.ok(link());
    await page.unmount();
    await describeRobot(null);
    await ros.setConnection('disconnected');
});

for (const [backend, description] of [['the emulator', EMULATOR], ['Gazebo', GAZEBO]]) {
    test(`Calibrate on ${backend} says how to get the wizard on a device lucyd does not answer`, async () => {
        const { teaser, close } = await open(description, [], { calibrate: 'leader' });
        assert.ok(await waitFor(() => /restart the stack on the Hardware backend/.test(teaser() ?? '')));
        await close();
    });
}

for (const [name, description, units, state] of [
    ['opening the page itself without real hardware', GAZEBO, ['lucy.gazebo'], undefined],
    ['Calibrate on real hardware, before the calibration node answers,', REAL, ['lucy.hardware', 'hardware.robot'], { calibrate: 'leader' }],
    ['Calibrate on a real arm started without the lucy target', REAL, ['inmoov_urdf.robot', 'hardware.robot'], { calibrate: 'leader' }],
] as const) {
    test(`${name} asks for no other backend`, async () => {
        const { teaser, close } = await open(description, units, state);
        await act(async () => new Promise((resolve) => setTimeout(resolve, 300)));
        assert.equal(teaser(), undefined);
        await close();
    });
}
