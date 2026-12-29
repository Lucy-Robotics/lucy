import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { describeRobot } from './describeRobot.ts';
import { fakeLucyd } from './fakeLucyd.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { ROUTES } from '../src/Constants/routes.ts';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { RobotInstancesProvider } from '../src/contexts/RobotInstancesContext.tsx';
import ConfigurationTabs from '../src/features/hardwareConfiguration/ConfigurationTabs.tsx';

const urdf = (plugin: string) => `<robot name="arm"><ros2_control><hardware><plugin>${plugin}</plugin></hardware></ros2_control></robot>`;
const EMULATOR = urdf('lucy_emulator_control/EmulatorSystem');
const GAZEBO = urdf('gz_ros2_control/GazeboSimSystem');
const REAL = urdf('lucy_ros2_control_hardware/LucySystemHardware');

async function open(description: string, units: readonly string[], state?: { calibrate: string }) {
    const lucyd = fakeLucyd(['emulator', 'hardware']);
    const ros = fakeRosConnection();
    const page = await render(React.createElement(MemoryRouter, { initialEntries: [{ pathname: ROUTES.robotConfiguration, state }] },
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotInstancesProvider, null, React.createElement(ConfigurationTabs)))));
    for (const unit of units) await lucyd.setUnit(`${unit}@inmoov_urdf`, 'active');
    await ros.setConnection('connected');
    await describeRobot(description);
    const teaser = () => page.container.querySelector('[data-testid=calibration-teaser-message]')?.textContent;
    const close = async () => {
        await page.unmount();
        await describeRobot(null);
        await ros.setConnection('disconnected');
        lucyd.restore();
    };
    return { page, teaser, close };
}

test('Calibrate without real hardware says how to get the wizard, and still leads to the manual page', async () => {
    const { page, teaser, close } = await open(EMULATOR, ['lucy.emulator'], { calibrate: 'leader' });
    assert.ok(await waitFor(() => /restart the stack on the Hardware backend/.test(teaser() ?? '')));
    const manual = [...page.container.querySelectorAll('button')].find((entry) => /manual configuration/i.test(entry.textContent ?? ''))!;
    await act(async () => manual.click());
    assert.ok(await waitFor(() => !teaser()));
    await close();
});

for (const [backend, description] of [['the emulator', EMULATOR], ['Gazebo', GAZEBO]]) {
    test(`Calibrate on ${backend} says how to get the wizard on a device lucyd does not answer`, async () => {
        const { teaser, close } = await open(description, [], { calibrate: 'leader' });
        assert.ok(await waitFor(() => /restart the stack on the Hardware backend/.test(teaser() ?? '')));
        await close();
    });
}

for (const [name, description, units, state] of [
    ['opening the page itself without real hardware', EMULATOR, ['lucy.emulator'], undefined],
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
