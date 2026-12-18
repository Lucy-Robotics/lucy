import './withoutMessageChannel.ts';
import { act, render } from './react-harness.ts';
import { afterEach, mock, test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosBridge } from './fakeRosBridge.ts';
import ConfigurationTabs from '../src/features/hardwareConfiguration/ConfigurationTabs.tsx';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { CalibrationStatusHandler } from '../src/Services/ros/handlers/CalibrationStatus.handler.ts';
import type { ConnectionStatus } from '../src/Services/ros/ros.service.ts';

const STATUS_TOPIC = '/lucy/calibration/status';
const desktopOnly = window.matchMedia;
window.matchMedia = (query: string) => ({ ...desktopOnly(query), matches: true });

const ros = fakeRosBridge();
CalibrationStatusHandler.getInstance();
let unmount: (() => Promise<void>) | null = null;

afterEach(async () => {
    await unmount?.();
    unmount = null;
    await ros.setConnection('disconnected');
    mock.timers.reset();
});

async function openConfiguration(connection: ConnectionStatus) {
    await ros.setConnection(connection);
    const page = await render(React.createElement(MemoryRouter, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(ConfigurationTabs))));
    unmount = page.unmount;
    return {
        activeTab: () => page.container.querySelector('.ant-tabs-tab-active')?.textContent ?? null,
        text: () => page.container.textContent ?? '',
        find: (selector: string) => page.container.querySelector(selector),
        buttons: () => [...page.container.querySelectorAll('button')].map((button) => button.textContent ?? ''),
    };
}

const tick = (ms: number) => act(async () => mock.timers.tick(ms));

test('Configuration opens on Calibrate with a loader while the calibration status is pending', async () => {
    const page = await openConfiguration('connected');

    assert.equal(page.activeTab(), 'Calibrate');
    assert.match(page.text(), /CHECKING CALIBRATION/);
    assert.doesNotMatch(page.text(), /ROBOT PACKAGE:/);
});

test('the calibration status replaces the loader on the Calibrate tab', async () => {
    const page = await openConfiguration('connected');

    await ros.receive(STATUS_TOPIC, { phase: 'unsupported' });

    assert.equal(page.activeTab(), 'Calibrate');
    assert.doesNotMatch(page.text(), /CHECKING CALIBRATION/);
    assert.ok(page.find('[data-testid=calibration-teaser][data-kind=coming-soon]'));
});

test('Calibrate waits for the ROS bridge with a Connect button while offline', async () => {
    const page = await openConfiguration('disconnected');

    assert.equal(page.activeTab(), 'Calibrate');
    assert.match(page.text(), /WAITING FOR ROS BRIDGE/);
    assert.ok(page.buttons().some((label) => /connect/i.test(label)));
});

test('Calibrate says the bridge is connecting while it connects', async () => {
    const page = await openConfiguration('connecting');

    assert.match(page.text(), /CONNECTING TO ROS BRIDGE/);
    assert.ok(!page.buttons().some((label) => /connect/i.test(label)));
});

test('a real arm status turns the Calibrate loader into the wizard', async () => {
    const page = await openConfiguration('connected');

    await ros.receive(STATUS_TOPIC, { phase: 'idle' });

    assert.equal(page.activeTab(), 'Calibrate');
    assert.ok(page.find('[data-testid=calibration-wizard]'));
});

test('the manual configuration shows alone when no calibration status comes within 5 s', async () => {
    mock.timers.enable({ apis: ['setTimeout'] });
    const page = await openConfiguration('connected');

    await tick(4999);
    assert.equal(page.activeTab(), 'Calibrate');

    await tick(1);
    assert.equal(page.activeTab(), null);
    assert.match(page.text(), /ROBOT PACKAGE:/);
});

test('a status before the 5 s keeps the Calibrate tab after the deadline', async () => {
    mock.timers.enable({ apis: ['setTimeout'] });
    const page = await openConfiguration('connected');

    await ros.receive(STATUS_TOPIC, { phase: 'unsupported' });
    await tick(5000);

    assert.equal(page.activeTab(), 'Calibrate');
});

test('a status received before Configuration opens shows the wizard without a loader', async () => {
    await ros.setConnection('connected');
    await ros.receive(STATUS_TOPIC, { phase: 'idle' });

    const page = await openConfiguration('connected');

    assert.doesNotMatch(page.text(), /CHECKING CALIBRATION/);
    assert.ok(page.find('[data-testid=calibration-wizard]'));
});

test('Configuration opened after 5 s of calibration silence shows the manual configuration at once', async () => {
    mock.timers.enable({ apis: ['setTimeout'] });
    await ros.setConnection('connected');
    await tick(5000);

    const page = await openConfiguration('connected');

    assert.equal(page.activeTab(), null);
    assert.match(page.text(), /ROBOT PACKAGE:/);
});

test('a bridge reconnect forgets the calibration status received before', async () => {
    await ros.setConnection('connected');
    await ros.receive(STATUS_TOPIC, { phase: 'idle' });
    await ros.setConnection('disconnected');

    const page = await openConfiguration('connected');

    assert.match(page.text(), /CHECKING CALIBRATION/);
});
