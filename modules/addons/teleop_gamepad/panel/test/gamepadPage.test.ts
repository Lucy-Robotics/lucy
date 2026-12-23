import '@panel-test/withoutMessageChannel.ts';
import { act, render, waitFor } from '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { MODULE_PAGES } from '@panel/features/panelModules.ts';
import GamepadPage from '../GamepadPage.tsx';
import { bindAxis, bindButton, capturedInput, unbindButton, type Controls } from '../bindings.ts';

const STATUS_TOPIC = '/lucy/teleop_gamepad/status';
const SET_PARAMETERS = '/lucy_teleop_gamepad/set_parameters_atomically';
const CONTROLS: Controls = {
    deadman: 5,
    throttle: { axis: 1, invert: false, deadzone: 0.05 },
    steering: { axis: 3, invert: false, deadzone: 0.05 },
    reverse: null,
    boost: null,
    speed_up: 3,
    speed_down: 2,
    stop: 1,
    navigation_toggle: null,
};
const STATUS = { enabled: false, max_speed: 1, speed_scale: 1, deadman: false, controller: 'xbox', controls: CONTROLS };
const REST = { axes: [0, 0, 1, 0, 0, 1, 0, 0], buttons: Array(11).fill(0) };
const pressing = (...indices: number[]) => ({ ...REST, buttons: REST.buttons.map((_, i) => (indices.includes(i) ? 1 : 0)) });

async function renderPage() {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const view = await render(React.createElement(GamepadPage));
    await ros.receive(STATUS_TOPIC, STATUS);
    // Like joy_node, which repeats its last message.
    let last = REST;
    const press = (joy: typeof REST) => ros.receiveMessage('/joy', last = joy);
    await press(REST);
    const repeat = setInterval(() => void press(last), 200);
    const unplug = () => clearInterval(repeat);
    const row = (action: string) => view.container.querySelector<HTMLElement>(`[data-action="${action}"]`)!;
    const binding = (action: string) => row(action).querySelector('.ant-tag')!.textContent;
    const click = (action: string, name: string) => act(async () => {
        row(action).querySelector<HTMLButtonElement>(`button[aria-label="${name}"]`)!.click();
    });
    const clickText = (text: string) => act(async () => {
        [...view.container.querySelectorAll('button')].find((button) => button.textContent === text)!.click();
    });
    const done = async () => {
        unplug();
        await view.unmount();
        await ros.setConnection('disconnected');
    };
    return { ros, view, row, binding, click, clickText, press, unplug, done };
}

test('the gamepad addon adds its page to the navigation', () => {
    assert.equal(MODULE_PAGES.find(({ path }) => path === '/gamepad')?.label, 'GAMEPAD');
});

test('rebinding takes the first button pressed', async () => {
    const page = await renderPage();
    await page.click('stop', 'Rebind Stop');
    assert.equal(page.binding('stop'), 'Press a button...');
    await page.press(pressing(7, 9));
    assert.equal(page.binding('stop'), 'Start');
    await page.done();
});

test('a button already in use is swapped, like in games', async () => {
    const page = await renderPage();
    await page.click('speed_up', 'Rebind Speed up');
    await page.press(pressing(1));
    assert.equal(page.binding('speed_up'), 'B');
    assert.equal(page.binding('stop'), 'Y');
    assert.match(page.view.container.textContent!, /Stop took the previous button/);
    await page.done();
});

test('the deadman cannot be cleared', async () => {
    const page = await renderPage();
    const clear = page.row('deadman').querySelector<HTMLButtonElement>('button[aria-label="Clear Deadman"]')!;
    assert.equal(clear.disabled, true);
    await page.done();
});

test('save sends the controller and the edited controls atomically', async () => {
    const page = await renderPage();
    await page.click('stop', 'Clear Stop');
    await page.clickText('Save');
    await waitFor(() => page.ros.serviceCalls(SET_PARAMETERS).length === 1);
    const [request] = page.ros.serviceCalls(SET_PARAMETERS) as { parameters: { name: string; value: { string_value: string } }[] }[];
    assert.deepEqual(request.parameters.map(({ name }) => name), ['controller', 'controls']);
    assert.equal(request.parameters[0].value.string_value, 'xbox');
    assert.deepEqual(JSON.parse(request.parameters[1].value.string_value), { ...CONTROLS, stop: null });
    await page.done();
});

test('reset asks the node for the controller defaults', async () => {
    const page = await renderPage();
    await page.clickText('Reset to defaults');
    const [request] = page.ros.serviceCalls(SET_PARAMETERS) as { parameters: { value: { string_value: string } }[] }[];
    assert.equal(request.parameters[1].value.string_value, '');
    await page.done();
});

test('the live view subscribes to /joy at 20 Hz at most', async () => {
    const page = await renderPage();
    assert.equal(page.ros.subscribeRequest('/joy')?.throttle_rate, 50);
    await page.done();
});

test('without a gamepad the page only asks for one', async () => {
    const page = await renderPage();
    const text = () => page.view.container.textContent!;
    assert.match(text(), /Controller.*Live.*Bindings/);
    page.unplug();
    assert.ok(await waitFor(() => /No gamepad on the robot yet/.test(text()), 2000));
    assert.doesNotMatch(text(), /Controller|Live|Bindings|Editing|reaches the robot/);
    await page.press(REST);
    assert.match(text(), /Bindings/);
    await page.done();
});

test('a resting trigger is not an axis move, a pushed stick is', () => {
    assert.equal(capturedInput('axis', REST, REST), null);
    assert.equal(capturedInput('axis', REST, { ...REST, axes: [0, 0, -1, 0.8, 0, 1, 0, 0] }), 2);
    assert.equal(capturedInput('button', pressing(5), pressing(5)), null);
});

test('the deadman is never left unbound by a swap or a clear', () => {
    const noStop = { ...CONTROLS, stop: null };
    assert.equal(bindButton(noStop, 'stop', 5).controls, noStop);
    assert.equal(unbindButton(CONTROLS, 'deadman'), CONTROLS);
    assert.equal(bindButton(CONTROLS, 'stop', 5).controls.deadman, 1);
});

test('reverse can be bound and cleared, and never steals a used axis', () => {
    const { controls } = bindAxis(CONTROLS, 'reverse', 2);
    assert.equal(controls.reverse?.axis, 2);
    const taken = bindAxis(CONTROLS, 'reverse', 1);
    assert.equal(taken.controls, CONTROLS);
    assert.match(taken.message!, /Throttle already uses that axis/);
});

test('binding the throttle to the steering axis swaps the two axes', () => {
    const { controls } = bindAxis(CONTROLS, 'throttle', 3);
    assert.equal(controls.throttle.axis, 3);
    assert.equal(controls.steering.axis, 1);
});
