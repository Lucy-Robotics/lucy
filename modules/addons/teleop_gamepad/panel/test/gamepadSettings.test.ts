import '@panel-test/withoutMessageChannel.ts';
import { act, render } from '@panel-test/react-harness.ts';
import { test, type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import type { ControlPage } from '@panel/features/panelModules.ts';
import gamepad from '../index.tsx';
import { controllerProfile, recognisedController } from '../controllers.ts';
import { inputHint } from '../inputHint.ts';
import { axisOf, bindAxis, bindButton, capturedInput, type ActionInfo, type Controls } from '../bindings.ts';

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
const action = (name: string, label: string, input: ActionInfo['input'], required = false): ActionInfo =>
    ({ action: name, label, input, hint: `${label} hint`, required });
const ACTIONS = [
    action('deadman', 'Deadman', 'button', true),
    action('boost', 'Boost', 'button'),
    action('stop', 'Stop', 'button'),
    action('speed_up', 'Speed up', 'button'),
    action('throttle', 'Throttle', 'axis', true),
    action('reverse', 'Reverse', 'axis'),
    action('steering', 'Steering', 'axis', true),
];
const STATUS = { enabled: false, max_speed: 1, speed_scale: 1, deadman: false, controller: 'xbox', controls: CONTROLS, actions: ACTIONS };
const REST = { axes: Array(6).fill(0), buttons: Array(15).fill(0) };
const pressing = (...indices: number[]) => ({ ...REST, buttons: REST.buttons.map((_, i) => (indices.includes(i) ? 1 : 0)) });

function RailAndWindow() {
    const { railItem, window: settings } = gamepad.useWindow({} as ControlPage);
    return React.createElement(React.Fragment, null, React.createElement('button', {
        'data-rail': true, title: railItem.disabledReason, disabled: railItem.disabled, onClick: railItem.onClick,
    }), settings);
}

async function renderPage(t: TestContext) {
    t.mock.timers.reset();
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const mounted = await render(React.createElement(RailAndWindow));
    await ros.receive(STATUS_TOPIC, STATUS);
    await act(async () => mounted.container.querySelector<HTMLButtonElement>('button[data-rail]')!.click());
    const view = { ...mounted, container: document.querySelector<HTMLElement>('.lucy-movable-modal')! };
    const press = (joy: typeof REST) => ros.receiveMessage('/joy', joy);
    await press(REST);
    const unplug = () => act(async () => t.mock.timers.tick(1000));
    const row = (action: string) => view.container.querySelector<HTMLElement>(`[data-action="${action}"]`)!;
    const binding = (action: string) => row(action).querySelector('.ant-tag')!.textContent;
    const click = (action: string, name: string) => act(async () => {
        row(action).querySelector<HTMLButtonElement>(`button[aria-label="${name}"]`)!.click();
    });
    const clickText = (text: string) => act(async () => {
        [...view.container.querySelectorAll('button')].find((button) => button.textContent === text)!.click();
    });
    const choose = async (name: string) => {
        const select = view.container.querySelector<HTMLElement>('.ant-select-selector')!;
        await act(async () => { select.dispatchEvent(new MouseEvent('mousedown', { bubbles: true })); });
        const option = [...document.querySelectorAll<HTMLElement>('.ant-select-item-option')].find((item) => item.textContent === name)!;
        await act(async () => option.click());
    };
    const save = () => [...view.container.querySelectorAll('button')].find((button) => button.textContent === 'Save')!;
    const done = async () => {
        await view.unmount();
        await ros.setConnection('disconnected');
    };
    return { ros, view, row, binding, click, clickText, choose, press, unplug, save, done };
}

test('the rail button waits for the gamepad node', async () => {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const view = await render(React.createElement(RailAndWindow));
    const button = view.container.querySelector<HTMLButtonElement>('button[data-rail]')!;
    assert.equal(button.disabled, true);
    await ros.receive(STATUS_TOPIC, STATUS);
    assert.equal(button.disabled, false);
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('a robot that describes no gamepad controls says so', async () => {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const view = await render(React.createElement(RailAndWindow));
    await ros.receive(STATUS_TOPIC, { actions: [], controller: 'xbox', controls: {} });
    const button = view.container.querySelector<HTMLButtonElement>('button[data-rail]')!;
    assert.equal(button.disabled, true);
    assert.equal(button.title, 'This robot has no gamepad controls');
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('hovering an input tells the action it is bound to', () => {
    const xbox = controllerProfile('xbox');
    assert.equal(inputHint(xbox, ACTIONS, CONTROLS, { buttons: [5] }), 'Guide: Deadman');
    assert.equal(inputHint(xbox, ACTIONS, CONTROLS, { buttons: [0] }), 'A: not used');
    assert.equal(inputHint(xbox, ACTIONS, CONTROLS, { axes: [0, 1], buttons: [7] }, 'Left stick'), 'Left stick Y: Throttle');
    assert.equal(inputHint(xbox, ACTIONS, CONTROLS, { buttons: [11, 12, 13, 14] }, 'D-pad'), 'D-pad: not used');
});

const DUALSENSE = {
    chrome: 'DualSense Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 0ce6)',
    firefox: '054c-0ce6-DualSense Wireless Controller',
    safari: 'DualSense Wireless Controller Extended Gamepad',
};

let frame: () => void;
const nextFrame = () => act(async () => frame());

function plugIn(t: TestContext, id: string, mapping = 'standard') {
    const buttons = Array.from({ length: 17 }, () => ({ pressed: false, value: 0 }));
    const pad = { id, mapping, connected: true, axes: [0, 0, 0, 0], buttons };
    Object.defineProperty(navigator, 'getGamepads', { configurable: true, value: () => [pad] });
    Object.assign(globalThis, { requestAnimationFrame: (poll: () => void) => { frame = poll; }, cancelAnimationFrame: () => {} });
    t.after(() => {
        Reflect.deleteProperty(navigator, 'getGamepads');
        localStorage.clear();
    });
}

test('a gamepad is recognised from the name each browser gives it', () => {
    const recognised = (id: string, standard = true) => recognisedController({ id, standard }, 'saved');
    for (const id of Object.values(DUALSENSE)) assert.equal(recognised(id), 'playstation', id);
    assert.equal(recognised('54c-9cc-Wireless Controller'), 'playstation');
    assert.equal(recognised('Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 09cc)'), 'playstation');
    assert.equal(recognised('Wireless Controller (STANDARD GAMEPAD Vendor: 045e Product: 0b13)'), 'xbox');
    assert.equal(recognised('45e-b13-Wireless Controller'), 'xbox');
    assert.equal(recognised('Xbox 360 Controller (XInput STANDARD GAMEPAD)'), 'xbox');
    assert.equal(recognised('046d-c21f-Logitech Gamepad F710'), 'xbox');
    assert.equal(recognised('Pad (STANDARD GAMEPAD Vendor: 1234 Product: 054c)'), 'saved');
    assert.equal(recognised(DUALSENSE.chrome, false), 'generic');
});

test('a DualSense is named and drawn by itself, with nothing to save', async (t) => {
    plugIn(t, DUALSENSE.chrome);
    const page = await renderPage(t);
    assert.equal(page.binding('stop'), 'Circle');
    assert.ok(page.view.container.querySelector('svg[aria-label^="PlayStation"]'));
    assert.equal(page.save().disabled, true);
    await page.click('stop', 'Clear Stop');
    await page.clickText('Save');
    const [request] = page.ros.serviceCalls(SET_PARAMETERS) as { parameters: { value: { string_value: string } }[] }[];
    assert.equal(request.parameters[0].value.string_value, 'xbox');
    assert.deepEqual(JSON.parse(request.parameters[1].value.string_value), { ...CONTROLS, stop: null });
    await page.done();
});

test('the controller picked for a gamepad wins over the recognised one, and is kept for it alone', async (t) => {
    plugIn(t, DUALSENSE.chrome);
    const first = await renderPage(t);
    await first.choose('Xbox, Logitech F710 (X mode)');
    assert.equal(first.binding('stop'), 'B');
    assert.equal(first.save().disabled, true);
    await first.done();
    const again = await renderPage(t);
    assert.equal(again.binding('stop'), 'B');
    plugIn(t, DUALSENSE.firefox);
    await nextFrame();
    assert.equal(again.binding('stop'), 'Circle');
    await again.done();
});

test('the gamepad of the robot keeps the saved controller, and picking one waits for Save', async (t) => {
    const page = await renderPage(t);
    assert.equal(page.binding('stop'), 'B');
    await page.choose('PlayStation (DualShock, DualSense)');
    assert.equal(page.binding('stop'), 'Circle');
    assert.equal(page.save().disabled, false);
    await page.done();
});

test('rebinding takes the first button pressed', async (t) => {
    const page = await renderPage(t);
    await page.click('stop', 'Rebind Stop');
    assert.equal(page.binding('stop'), 'Press a button...');
    await page.press(pressing(7, 9));
    assert.equal(page.binding('stop'), 'Left stick press');
    await page.done();
});

test('a button already in use is swapped, like in games', async (t) => {
    const page = await renderPage(t);
    await page.click('speed_up', 'Rebind Speed up');
    await page.press(pressing(1));
    assert.equal(page.binding('speed_up'), 'B');
    assert.equal(page.binding('stop'), 'Y');
    assert.match(page.view.container.textContent!, /Stop took the previous button/);
    await page.done();
});

test('the deadman cannot be cleared', async (t) => {
    const page = await renderPage(t);
    const clear = page.row('deadman').querySelector<HTMLButtonElement>('button[aria-label="Clear Deadman"]')!;
    assert.equal(clear.disabled, true);
    await page.done();
});

test('save sends the controller and the edited controls atomically', async (t) => {
    const page = await renderPage(t);
    await page.click('stop', 'Clear Stop');
    await page.clickText('Save');
    const [request] = page.ros.serviceCalls(SET_PARAMETERS) as { parameters: { name: string; value: { string_value: string } }[] }[];
    assert.deepEqual(request.parameters.map(({ name }) => name), ['controller', 'controls']);
    assert.equal(request.parameters[0].value.string_value, 'xbox');
    assert.deepEqual(JSON.parse(request.parameters[1].value.string_value), { ...CONTROLS, stop: null });
    await page.done();
});

test('reset asks the node for the controller defaults', async (t) => {
    const page = await renderPage(t);
    await page.clickText('Reset to defaults');
    const [request] = page.ros.serviceCalls(SET_PARAMETERS) as { parameters: { value: { string_value: string } }[] }[];
    assert.equal(request.parameters[1].value.string_value, '');
    await page.done();
});

test('the live view subscribes to /joy at 20 Hz at most', async (t) => {
    const page = await renderPage(t);
    assert.equal(page.ros.subscribeRequest('/joy')?.throttle_rate, 50);
    await page.done();
});

test('without a gamepad the window only asks for one', async (t) => {
    const page = await renderPage(t);
    const text = () => page.view.container.textContent!;
    assert.match(text(), /Xbox.*Deadman.*Throttle.*Save/);
    await page.unplug();
    assert.match(text(), /No gamepad on the robot yet/);
    assert.doesNotMatch(text(), /Xbox|Deadman|Throttle|Save|reaches the robot/);
    await page.press(REST);
    assert.match(text(), /Deadman/);
    await page.done();
});

test('the controller list opens above the window', async (t) => {
    const page = await renderPage(t);
    const select = page.view.container.querySelector<HTMLElement>('.ant-select-selector')!;
    await act(async () => { select.dispatchEvent(new MouseEvent('mousedown', { bubbles: true })); });
    const zIndex = (element: Element) => Number(getComputedStyle(element).zIndex);
    assert.ok(zIndex(document.querySelector('.ant-select-dropdown')!) > zIndex(page.view.container.parentElement!));
    await page.done();
});

test('any gamepad shows each button on or off and the value of each axis', async (t) => {
    const page = await renderPage(t);
    await page.choose('Any gamepad (raw values)');
    await page.press({ axes: [0, -0.5, 1], buttons: Array.from({ length: 21 }, (_, i) => (i === 20 ? 1 : 0)) });
    const drawing = page.view.container.querySelector('svg[aria-label="Raw gamepad values"]')!;
    assert.equal(drawing.querySelectorAll('[data-button]').length, 21);
    assert.deepEqual([...drawing.querySelectorAll('[data-on="true"]')].map((button) => button.textContent), ['20']);
    assert.deepEqual([...drawing.querySelectorAll('[data-axis]')].map((axis) => axis.textContent), ['00.00', '1-0.50', '21.00']);
    await page.done();
});

test('a resting trigger is not an axis move, a pushed stick is', () => {
    assert.equal(capturedInput('axis', REST, REST), null);
    assert.equal(capturedInput('axis', REST, { ...REST, axes: [0, 0, 0, 0.8, 0, 0] }), 3);
    assert.equal(capturedInput('button', pressing(5), pressing(5)), null);
});

test('the deadman is never left unbound by a swap', () => {
    const noStop = { ...CONTROLS, stop: null };
    assert.equal(bindButton(noStop, ACTIONS, 'stop', 5).controls, noStop);
    assert.equal(bindButton(CONTROLS, ACTIONS, 'stop', 5).controls.deadman, 1);
});

test('reverse can be bound, and never steals a used axis', () => {
    const { controls } = bindAxis(CONTROLS, ACTIONS, 'reverse', 2);
    assert.equal(axisOf(controls, 'reverse')?.axis, 2);
    const taken = bindAxis(CONTROLS, ACTIONS, 'reverse', 1);
    assert.equal(taken.controls, CONTROLS);
    assert.match(taken.message!, /Throttle already uses that axis/);
});

test('binding the throttle to the steering axis swaps the two axes', () => {
    const { controls } = bindAxis(CONTROLS, ACTIONS, 'throttle', 3);
    assert.equal(axisOf(controls, 'throttle')?.axis, 3);
    assert.equal(axisOf(controls, 'steering')?.axis, 1);
});
