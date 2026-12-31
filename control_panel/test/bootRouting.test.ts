/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, openPageAt, render, wait, waitFor } from './react-harness.ts';
import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { describeRobot } from './describeRobot.ts';
import { fakeLucyd, refusingLucyd } from './fakeLucyd.ts';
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

/** Opens the panel connected to a real arm of `robot` whose bound preset is not active. */
async function openPanel(robot: string) {
    const ros = fakeRosConnection({ services: {
        '/config/get': { ...HARDWARE_CONFIG(), robot_package: robot },
        '/config/activate': { success: true, message: '' },
        '/lucy/hardware_identity': { state: 'match', adapter_serial: 'S', matched_config: 'bound', config_active: false, control_allowed: false, message: '' },
    } });
    fakePipeline(ros, () => ({ success: true, message: '', boards_flashed: [], errors: [] }));
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(ActiveHardwareRosProvider, null,
        React.createElement(RobotInstancesProvider, null, React.createElement(Boot)))));
    const activations = () => ros.serviceCalls('/config/activate').length;
    const settle = () => act(() => wait(300));
    const close = async () => {
        await page.unmount();
        await describeRobot(null);
        await ros.setConnection('disconnected');
    };
    return { connect: () => ros.setConnection('connected'), activations, settle, close };
}

/** Connects to an arm of `robot` while lucyd runs `unit` for inmoov_urdf. */
async function plugArm(unit: string | null, robot = 'inmoov_urdf') {
    const lucyd = fakeLucyd(['emulator', 'hardware']);
    const { connect, activations, settle, close } = await openPanel(robot);
    if (unit) await lucyd.setUnit(`${unit}@inmoov_urdf`, 'active');
    await connect();
    return { lucyd, activations, settle, close: () => close().then(lucyd.restore) };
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

for (const [page, url, expected] of [
    ['a phone, which cannot know whose robot answers, activates no preset', 'http://192.168.1.20:4004/', 0],
    ['this machine without lucyd activates the bound preset once', 'http://localhost:4004/', 1],
] as const) {
    test(`connecting from ${page}`, async () => {
        const lucyd = refusingLucyd();
        openPageAt(url);
        const { connect, activations, settle, close } = await openPanel('inmoov_urdf');
        await connect();
        await describeRobot(REAL);
        await settle();
        const count = activations();
        await close();
        openPageAt('http://localhost/');
        lucyd.restore();
        assert.equal(count, expected);
    });
}
