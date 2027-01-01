import '@panel-test/withoutMessageChannel.ts';
import { act, render, wait } from '@panel-test/react-harness.ts';
import { test, type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { drawnLayout } from '../controllers.ts';
import { GamepadSettings } from '../GamepadSettings.tsx';
import type { GamepadStatus } from '../gamepadNode.ts';

globalThis.requestAnimationFrame = (frame) => setTimeout(() => frame(0), 0) as unknown as number;
globalThis.cancelAnimationFrame = (frame) => clearTimeout(frame);

const DUALSENSE = 'DualSense Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 0ce6)';
const XBOX = 'Xbox 360 Controller (XInput STANDARD GAMEPAD)';
const SET_PARAMETERS = '/lucy_teleop_gamepad/set_parameters_atomically';
const axis = (index: number) => ({ axis: index, invert: false, deadzone: 0.08 });
const CONTROLS = {
    deadman: 9, throttle: axis(5), reverse: axis(4), steering: axis(0),
    boost: 1, speed_up: 3, speed_down: 2, stop: 0, navigation_toggle: null,
};
const REST = { axes: Array(6).fill(0), buttons: Array(15).fill(0) };

async function openWindow(t: TestContext, { plugged = null as string | null, controller = 'xbox' } = {}) {
    let pads: object[] = [];
    let pressed = -1;
    const plug = (id: string | null, mapping = 'standard') => act(async () => {
        pads = id ? [{
            id, connected: true, mapping, axes: [0, 0, 0, 0],
            get buttons() { return Array.from({ length: 17 }, (_, i) => ({ pressed: i === pressed, value: Number(i === pressed) })); },
        }] : [];
        await wait(20);
    });
    Object.defineProperty(navigator, 'getGamepads', { configurable: true, value: () => pads });
    const ros = fakeRosConnection({ services: { [SET_PARAMETERS]: { result: { successful: true, reason: '' } } } });
    await ros.setConnection('connected');
    if (plugged) await plug(plugged);
    const status = { controller, controls: CONTROLS, actions: [{ action: 'stop', input: 'button', label: 'Stop', hint: '' }] } as unknown as GamepadStatus;
    const view = await render(React.createElement(GamepadSettings, { status }));
    t.after(async () => {
        await view.unmount();
        await ros.setConnection('disconnected');
        Reflect.deleteProperty(navigator, 'getGamepads');
    });
    const click = (selector: string) => act(async () => view.container.querySelector<HTMLElement>(selector)!.click());
    return {
        ros, plug,
        text: () => view.container.textContent!,
        source: () => view.container.querySelector<HTMLInputElement>('input[type="radio"]:checked')!.value,
        drawing: () => view.container.querySelector('svg[aria-label$="gamepad"], svg[aria-label^="Raw"]')?.getAttribute('aria-label'),
        choose: (source: string) => click(`input[value="${source}"]`),
        click,
        clickText: (label: string) => act(async () => {
            [...view.container.querySelectorAll('button')].find((button) => button.textContent === label)!.click();
        }),
        chooseLayout: async (name: string) => {
            const select = view.container.querySelector<HTMLElement>('.ant-select-selector')!;
            await act(async () => { select.dispatchEvent(new MouseEvent('mousedown', { bubbles: true })); });
            const option = [...document.querySelectorAll<HTMLElement>('.ant-select-item-option')].find((item) => item.textContent === name)!;
            await act(async () => option.click());
        },
        press: (button: number) => act(async () => { pressed = button; await wait(20); }),
        robotGamepad: (joy = REST) => ros.receiveMessage('/joy', joy),
        saved: () => (ros.serviceCalls(SET_PARAMETERS) as { parameters: { value: { string_value: string } }[] }[])
            .map(({ parameters }) => parameters[0].value.string_value),
        sent: () => ros.operations().filter((operation) => !operation.startsWith('subscribe')),
    };
}

test('the window opens on the gamepad of this device, else on the one of the robot', async (t) => {
    const page = await openWindow(t, { plugged: DUALSENSE });
    assert.equal(page.source(), 'browser');
    await page.plug(null);
    assert.equal(page.source(), 'car');
    assert.deepEqual(page.sent(), []);
});

test('a gamepad that appears on this device is shown, even while the one of the robot sends', async (t) => {
    const page = await openWindow(t);
    await page.robotGamepad();
    assert.equal(page.source(), 'car');
    await page.plug(DUALSENSE);
    assert.equal(page.source(), 'browser');
    assert.deepEqual(page.sent(), []);
});

test('a source chosen by hand stays when a gamepad comes or goes', async (t) => {
    const page = await openWindow(t, { plugged: DUALSENSE });
    await page.choose('car');
    await page.plug(null);
    await page.plug(DUALSENSE);
    assert.equal(page.source(), 'car');
    await page.choose('browser');
    await page.plug(null);
    assert.equal(page.source(), 'browser');
});

test('a gamepad that appears during a rebind does not answer for the one of the robot', async (t) => {
    const page = await openWindow(t);
    await page.robotGamepad();
    await page.click('button[aria-label="Rebind Stop"]');
    await page.press(3);
    await page.plug(DUALSENSE);
    assert.equal(page.source(), 'car');
    assert.match(page.text(), /Press a button\.\.\./);
});

test('a DualSense is drawn as a PlayStation gamepad and nothing is saved by itself', async (t) => {
    const page = await openWindow(t, { plugged: DUALSENSE });
    assert.match(page.drawing()!, /PlayStation/);
    assert.equal([...document.querySelectorAll('button')].find((button) => button.textContent === 'Save')!.disabled, true);
    await page.click('button[aria-label="Clear Stop"]');
    assert.match(page.drawing()!, /PlayStation/);
    await page.clickText('Save');
    await page.clickText('Reset to defaults');
    assert.deepEqual(page.saved(), ['xbox', 'xbox']);
});

test('a layout chosen by hand stays, and saves', async (t) => {
    const page = await openWindow(t, { plugged: DUALSENSE, controller: 'playstation' });
    await page.chooseLayout('Xbox, Logitech F710 (X mode)');
    assert.match(page.drawing()!, /Xbox/);
    await page.clickText('Save');
    assert.match(page.drawing()!, /Xbox/);
    assert.deepEqual(page.saved(), ['xbox']);
});

test('only a Sony gamepad changes the drawing, and raw values stay raw', async (t) => {
    assert.equal(drawnLayout('xbox', 'Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 09cc)'), 'playstation');
    assert.equal(drawnLayout('xbox', '054c-0ce6-DualSense Wireless Controller'), 'playstation');
    assert.equal(drawnLayout('xbox', XBOX), 'xbox');
    assert.equal(drawnLayout('playstation', XBOX), 'playstation');
    assert.equal(drawnLayout('generic', DUALSENSE), 'generic');
    const page = await openWindow(t);
    await page.plug(DUALSENSE, '');
    assert.match(page.drawing()!, /Xbox/);
});

test('a DualSense read through the robot tells where its touchpad is, only when this device sees it', async (t) => {
    const page = await openWindow(t, { plugged: DUALSENSE });
    const hint = /Touchpad and sensors: choose "Plugged into this device"\./;
    assert.doesNotMatch(page.text(), hint);
    await page.choose('car');
    await page.robotGamepad();
    assert.match(page.text(), hint);
    await page.plug(XBOX);
    assert.doesNotMatch(page.text(), hint);
});
