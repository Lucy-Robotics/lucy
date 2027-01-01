/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, render, wait, waitFor } from './react-harness.ts';
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { describeRobot } from './describeRobot.ts';
import { fakeLucyd } from './fakeLucyd.ts';
import { fakePipeline } from './fakePipeline.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { HARDWARE_CONFIG } from './fixtures/backendReplies.ts';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { RobotInstancesProvider } from '../src/contexts/RobotInstancesContext.tsx';
import { useBootRouting } from '../src/features/hardwareConfiguration/calibration/useBootRouting.ts';

const REAL = '<robot name="arm"><ros2_control><hardware><plugin>lucy_ros2_control_hardware/LucySystemHardware</plugin></hardware></ros2_control></robot>';

// The messages of antd keep timers.
after(() => { setImmediate(() => process.exit()); });

const Boot = () => {
    useBootRouting();
    return null;
};

/** Connects to a real arm of `robot` whose bound preset is not active, while lucyd runs `unit` for inmoov_urdf. */
async function plugArm(unit: string | null, robot = 'inmoov_urdf', flashing = Promise.resolve()) {
    const lucyd = fakeLucyd(['emulator', 'hardware']);
    let isFlashed = false;
    const ros = fakeRosConnection({ services: {
        '/config/get': { ...HARDWARE_CONFIG(), robot_package: robot },
        '/config/activate': { success: true, message: '' },
        '/lucy/hardware_identity': () => ({ state: 'match', adapter_serial: 'S', matched_config: 'bound', config_active: isFlashed, control_allowed: false, message: '' }),
    } });
    fakePipeline(ros, async () => {
        await flashing;
        isFlashed = true;
        return { success: true, message: '', boards_flashed: [], errors: [] };
    });
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(ActiveHardwareRosProvider, null,
        React.createElement(RobotInstancesProvider, null, React.createElement(Boot)))));
    if (unit) await lucyd.setUnit(`${unit}@inmoov_urdf`, 'active');
    await ros.setConnection('connected');
    const activations = () => ros.serviceCalls('/config/activate').length;
    const settle = () => act(() => wait(300));
    const close = async () => {
        await page.unmount();
        await describeRobot(null);
        await ros.setConnection('disconnected');
        lucyd.restore();
    };
    return { ros, lucyd, activations, settle, close };
}

for (const [answer, unit, robot] of [
    ['a real robot instead of the emulated one', 'lucy.emulator', 'inmoov_urdf'],
    ['another real robot', 'lucy.hardware', 'marty_urdf'],
]) {
    test(`connecting activates no preset when lucy_api answers for ${answer}`, async () => {
        const { lucyd, activations, settle, close } = await plugArm(unit, robot);
        await settle();
        const beforeDescription = activations();
        await describeRobot(REAL);
        await settle();
        const described = activations();
        await lucyd.shutDown();
        await settle();
        const withoutLucyd = activations();
        await close();
        assert.deepEqual({ beforeDescription, described, withoutLucyd }, { beforeDescription: 0, described: 0, withoutLucyd: 0 });
    });
}

for (const [name, unit] of [
    ['the arm lucyd runs', 'lucy.hardware'],
    ['an arm started without the lucy target', 'inmoov_urdf.robot'],
    ['an arm started without lucyd', null],
]) {
    test(`connecting activates the bound preset of ${name}, once`, async () => {
        const { activations, settle, close } = await plugArm(unit);
        await describeRobot(REAL);
        const isActivated = await waitFor(() => activations() > 0);
        await settle();
        const count = activations();
        await close();
        assert.deepEqual({ isActivated, count }, { isActivated: true, count: 1 });
    });
}

test('an arm that reconnects while its preset is being activated does not have it activated again', async () => {
    let endFlash = () => {};
    const { ros, activations, settle, close } = await plugArm(null, undefined, new Promise((resolve) => { endFlash = resolve; }));
    const isActivated = await waitFor(() => activations() > 0);
    await ros.setConnection('disconnected');
    await ros.setConnection('connected');
    await settle();
    const whileFlashing = activations();
    endFlash();
    await settle();
    const count = activations();
    await close();
    assert.deepEqual({ isActivated, whileFlashing, count }, { isActivated: true, whileFlashing: 1, count: 1 });
});
