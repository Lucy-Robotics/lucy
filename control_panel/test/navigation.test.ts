/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { render } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { describeRobot } from './describeRobot.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';

(globalThis as { LUCY_MODULES?: string[] }).LUCY_MODULES = ['poses'];
const { Navigation } = await import('../src/Components/Navigation.tsx');
const { ActiveHardwareRosProvider } = await import('../src/contexts/ActiveHardwareRosContext.tsx');

const robot = (plugin: string) => `<robot name="arm"><ros2_control><hardware><plugin>${plugin}</plugin></hardware></ros2_control></robot>`;

test('the header shows its page buttons only when there are two pages or more', async () => {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(Navigation))));
    const buttons = () => [...page.container.querySelectorAll('.nav-item-btn')].map((button) => button.getAttribute('aria-label'));

    await describeRobot(robot('lucy_emulator_control/EmulatorSystem'));
    assert.deepEqual(buttons(), []);
    assert.equal(page.container.querySelector('nav'), null);

    await describeRobot(robot('lucy_ros2_control_hardware/LucySystemHardware'));
    assert.deepEqual(buttons(), ['CONTROL', 'CONFIGURATION']);

    await describeRobot(null);
    await page.unmount();
    await ros.setConnection('disconnected');
});
