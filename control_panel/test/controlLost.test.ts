import './withoutMessageChannel.ts';
import { act, render } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { ControlLostAlert } from '../src/Components/ControlLostAlert.tsx';
import { ControlLossWatch } from '../src/Services/ros/controlLoss.ts';
import { ControlModeHandler } from '../src/Services/ros/handlers/ControlMode.handler.ts';

const ACTIVE = '/lucy/active_client';
const BLOCKED = '/lucy/control_blocked';
const NO_POWER = 'servos are not powered, connect the power supply';

async function pageInControl() {
    sessionStorage.clear();
    (ControlLossWatch as unknown as { instance: null }).instance = null;
    ControlModeHandler.cleanup();
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const page = await render(React.createElement(ControlLostAlert));
    await ros.receive(ACTIVE, ControlModeHandler.getInstance().clientId);
    const alert = () => page.container.querySelector('[role=alertdialog]')?.textContent ?? '';
    assert.equal(alert(), '');
    return {
        ros,
        alert,
        acknowledge: () => act(async () => page.container.querySelector('button')!.click()),
        close: async () => {
            await page.unmount();
            await ros.setConnection('disconnected');
        },
    };
}

test('losing the motor power says so until the user acknowledges it', async () => {
    const page = await pageInControl();
    await page.ros.receive(BLOCKED, NO_POWER);
    await page.ros.receive(ACTIVE, '');
    assert.match(page.alert(), /CONTROL LOST.*Servos are not powered/);

    await page.ros.receive(BLOCKED, '');
    assert.match(page.alert(), /Servos are not powered/);
    await page.acknowledge();
    assert.equal(page.alert(), '');
    await page.close();
});

test('a reason that arrives just after the loss is shown', async () => {
    const page = await pageInControl();
    await page.ros.receive(ACTIVE, '');
    assert.match(page.alert(), /stopped hearing from this page/);
    await page.ros.receive(BLOCKED, NO_POWER);
    assert.match(page.alert(), /Servos are not powered/);
    await page.close();
});

test('losing the connection while in control is reported', async () => {
    const page = await pageInControl();
    await page.ros.setConnection('disconnected');
    assert.match(page.alert(), /connection with Lucy was lost/);
    await page.close();
});

test('releasing control on purpose shows nothing', async () => {
    const page = await pageInControl();
    ControlModeHandler.getInstance().releaseControl();
    await page.ros.receive(ACTIVE, '');
    assert.equal(page.alert(), '');
    assert.equal(new ControlLossWatch().get(), null);
    await page.close();
});

test('losing control just after releasing it and taking it back is reported', async () => {
    const page = await pageInControl();
    const control = ControlModeHandler.getInstance();
    control.releaseControl();
    await page.ros.receive(ACTIVE, '');
    await page.ros.receive(ACTIVE, control.clientId);
    await page.ros.receive(ACTIVE, '');
    assert.match(page.alert(), /CONTROL LOST/);
    await page.close();
});

test('a client that never had control sees nothing when another one loses it', async () => {
    const page = await pageInControl();
    ControlModeHandler.getInstance().releaseControl();
    await page.ros.receive(ACTIVE, 'another-panel');
    await page.ros.receive(ACTIVE, '');
    assert.equal(page.alert(), '');
    await page.close();
});

test('reloading the page while in control is reported when it comes back', async () => {
    const page = await pageInControl();
    assert.match(new ControlLossWatch().get()!.reason, /page was reloaded/);
    await page.close();
});

test('a loss nobody acknowledged is still there after a reload', async () => {
    const page = await pageInControl();
    await page.ros.receive(BLOCKED, NO_POWER);
    await page.ros.receive(ACTIVE, '');
    assert.equal(new ControlLossWatch().get()!.reason, NO_POWER);
    await page.close();
});
