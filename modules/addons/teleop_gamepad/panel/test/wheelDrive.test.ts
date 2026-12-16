import '@panel-test/withoutMessageChannel.ts';
import { act, render, wait } from '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosBridge } from '@panel-test/fakeRosBridge.ts';
import type { ControlPage } from '@panel/features/panelModules.ts';
import { WheelDrive } from '../WheelDrive.tsx';
import { batteryPercent, steeringAngle } from '../wheelDriveReadout.ts';

// jsdom reports a hidden page unless told it is visual.
Object.defineProperty(document, 'hidden', { configurable: true, get: () => false });

const ENABLE = '/lucy/teleop_gamepad/enable';
const enableRequests = (ros: ReturnType<typeof fakeRosBridge>) => ros.serviceCalls(ENABLE).map((args) => args?.data);
const STATUS = { enabled: false, max_speed: 1, speed_scale: 0.5, deadman: false };
const CONTROLS = {
    deadman: 5,
    throttle: { axis: 1, invert: false, deadzone: 0.05 },
    steering: { axis: 3, invert: false, deadzone: 0.05 },
    speed_up: 3, speed_down: 2, stop: 1, navigation_toggle: null,
};
const DRIVING = { ...STATUS, enabled: true, max_steering: 0.34, controller: 'xbox', controls: CONTROLS, source: null };
const PANEL_JOY = '/lucy/teleop_gamepad/panel_joy';
type Joy = { axes: number[]; buttons: number[] };

const page = (isSending: boolean): ControlPage => ({
    isSending, joints: [], loadPose: () => {}, publishPose: () => {}, moveJointFraction: () => {},
});

async function renderWheelDrive(isSending: boolean, status: object = STATUS) {
    const ros = fakeRosBridge();
    await ros.setConnection('connected');
    const view = await render(React.createElement(WheelDrive, { params: {}, page: page(isSending) }));
    await ros.receive('/lucy/teleop_gamepad/status', status);
    const gamepadSwitch = () => view.container.querySelector<HTMLButtonElement>('button[aria-label="Drive"]')!;
    const keyboardSwitch = () => view.container.querySelector<HTMLButtonElement>('button[aria-label="Keyboard drive"]')!;
    const joys = () => ros.publishedMessages(PANEL_JOY) as Joy[];
    return { ros, view, gamepadSwitch, keyboardSwitch, joys };
}

const key = (type: 'keydown' | 'keyup', code: string) => act(async () => {
    window.dispatchEvent(new window.KeyboardEvent(type, { code, bubbles: true }));
});

async function keyboardDriving() {
    const harness = await renderWheelDrive(true, DRIVING);
    await act(async () => harness.keyboardSwitch().click());
    await key('keydown', 'KeyW');
    await act(() => wait(120));
    return harness;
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

test('holding W publishes the deadman at 20 Hz and releasing it sends one released message', async () => {
    const { ros, view, joys } = await keyboardDriving();
    const held = joys();
    assert.ok(held.length >= 2 && held.every((joy) => joy.buttons[5] === 1));
    assert.ok(held[held.length - 1].axes[1] > 0);
    assert.match(view.container.textContent!, /Command 0\.\d\d m\/s/);
    await key('keyup', 'KeyW');
    const count = joys().length;
    assert.equal(joys()[count - 1].buttons[5], 0);
    await act(() => wait(120));
    assert.equal(joys().length, count);
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('a window blur releases the keys and stops publishing', async () => {
    const { ros, view, joys } = await keyboardDriving();
    await act(async () => { window.dispatchEvent(new window.Event('blur')); });
    const count = joys().length;
    assert.equal(joys()[count - 1].buttons[5], 0);
    await act(() => wait(120));
    assert.equal(joys().length, count);
    await act(async () => { window.dispatchEvent(new window.Event('focus')); });
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('Space stops at once while the key is still down', async () => {
    const { ros, view, joys } = await keyboardDriving();
    await key('keydown', 'Space');
    const count = joys().length;
    assert.equal(joys()[count - 1].buttons[5], 0);
    await act(() => wait(120));
    assert.equal(joys().length, count);
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('nothing is published while Control Robot is OFF', async () => {
    const { ros, view, keyboardSwitch, joys } = await renderWheelDrive(false, DRIVING);
    assert.equal(keyboardSwitch().disabled, true);
    assert.equal(view.container.querySelector('[aria-label="Drive pad"]')!.getAttribute('aria-disabled'), 'true');
    await key('keydown', 'KeyW');
    await act(() => wait(120));
    assert.deepEqual(joys(), []);
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('speed and steering show values from the VESC telemetry and servo command', async () => {
    const { ros, view } = await renderWheelDrive(true);
    assert.match(view.container.textContent!, /Speed-/);
    await ros.receiveMessage('/sensors/core', { state: { speed: 4614, voltage_input: 12 } });
    await ros.receiveMessage('/sensors/servo_position_command', { data: 0.5 - 0.88 * 0.1 });
    assert.match(view.container.textContent!, /Speed1\.00 m\/s/);
    assert.match(view.container.textContent!, /Steering5\.7°/);
    await view.unmount();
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
