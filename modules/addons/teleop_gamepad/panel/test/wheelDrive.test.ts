import '@panel-test/withoutMessageChannel.ts';
import { render } from '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosBridge } from '@panel-test/fakeRosBridge.ts';
import type { ControlPage } from '@panel/features/panelModules.ts';
import { WheelDrive } from '../WheelDrive.tsx';
import { batteryPercent, steeringAngle } from '../wheelDriveReadout.ts';

const ENABLE = '/lucy/teleop_gamepad/enable';
const enableRequests = (ros: ReturnType<typeof fakeRosBridge>) => ros.serviceCalls(ENABLE).map((args) => args?.data);
const STATUS = { enabled: false, max_speed: 1, speed_scale: 0.5, deadman: false };

const page = (isSending: boolean): ControlPage => ({
    isSending, joints: [], loadPose: () => {}, publishPose: () => {}, moveJointFraction: () => {},
});

async function renderWheelDrive(isSending: boolean) {
    const ros = fakeRosBridge();
    await ros.setConnection('connected');
    const view = await render(React.createElement(WheelDrive, { params: {}, page: page(isSending) }));
    await ros.receive('/lucy/teleop_gamepad/status', STATUS);
    const gamepadSwitch = () => view.container.querySelector<HTMLButtonElement>('button[aria-label="Gamepad drive"]')!;
    return { ros, view, gamepadSwitch };
}

test('the gamepad switch is locked while Control Robot is OFF', async () => {
    const { ros, view, gamepadSwitch } = await renderWheelDrive(false);
    assert.equal(gamepadSwitch().disabled, true);
    await view.rerender(React.createElement(WheelDrive, { params: {}, page: page(true) }));
    assert.equal(gamepadSwitch().disabled, false);
    assert.match(view.container.textContent!, /Max speed 50 % \(0\.50 m\/s\)/);
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('turning Control Robot OFF switches the gamepad off', async () => {
    const { ros, view } = await renderWheelDrive(true);
    assert.deepEqual(enableRequests(ros), []);
    await view.rerender(React.createElement(WheelDrive, { params: {}, page: page(false) }));
    assert.deepEqual(enableRequests(ros), [false]);
    await view.unmount();
    assert.equal(enableRequests(ros).length, 1);
    await ros.setConnection('disconnected');
});

test('leaving the page while in control switches the gamepad off', async () => {
    const { ros, view } = await renderWheelDrive(true);
    await view.unmount();
    assert.deepEqual(enableRequests(ros), [false]);
    await ros.setConnection('disconnected');
});

test('the battery percent is linear from 3.3 V to 4.2 V a cell, clamped', () => {
    assert.equal(batteryPercent(9.9, 3), 0);
    assert.equal(batteryPercent(12.6, 3), 100);
    assert.equal(batteryPercent(11.25, 3), 50);
    assert.equal(batteryPercent(8, 3), 0);
    assert.equal(batteryPercent(13.5, 3), 100);
});

test('the servo position maps back to the steering angle', () => {
    assert.ok(Math.abs(steeringAngle(0.5, -0.88, 0.5)) < 1e-9);
    assert.ok(Math.abs(steeringAngle(0.5 - 0.88 * 0.34, -0.88, 0.5) - 0.34) < 1e-9);
});
