import '@panel-test/withoutMessageChannel.ts';
import { act, render, wait } from '@panel-test/react-harness.ts';
import { test, type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { drawnLayout } from '../controllers.ts';
import { GamepadSettings } from '../GamepadSettings.tsx';
import { chosenSource, drivingSource } from '../gamepadSource.ts';
import type { GamepadStatus } from '../gamepadNode.ts';

globalThis.requestAnimationFrame = (frame) => setTimeout(() => frame(0), 0) as unknown as number;
globalThis.cancelAnimationFrame = (frame) => clearTimeout(frame);

const DUALSENSE = 'DualSense Wireless Controller (STANDARD GAMEPAD)';
const XBOX = 'Xbox 360 Controller (XInput STANDARD GAMEPAD)';
const SET_PARAMETERS = '/lucy_teleop_gamepad/set_parameters_atomically';
const axis = (index: number) => ({ axis: index, invert: false, deadzone: 0.08 });
const CONTROLS = {
    deadman: 9, throttle: axis(5), reverse: axis(4), steering: axis(0),
    boost: 1, speed_up: 3, speed_down: 2, stop: 0, navigation_toggle: null,
};
const REST = { axes: Array(6).fill(0), buttons: Array(15).fill(0) };

async function openWindow(t: TestContext, { plugged = null as string | null, controller = 'xbox', lucyOn = '10.9.8.7' } = {}) {
    let pads: object[] = [];
    let pressed = -1;
    const plug = (id: string | null, mapping = 'standard') => act(async () => {
        pads = id ? [{
            id, connected: true, mapping, vibrationActuator: {}, axes: [0, 0, 0, 0],
            get buttons() { return Array.from({ length: 17 }, (_, i) => ({ pressed: i === pressed, value: Number(i === pressed) })); },
        }] : [];
        await wait(20);
    });
    Object.defineProperty(navigator, 'getGamepads', { configurable: true, value: () => pads });
    const ros = fakeRosConnection({ services: { [SET_PARAMETERS]: { result: { successful: true, reason: '' } } } });
    await ros.setConnection('connected');
    Object.assign(ros.bridge, { url: `ws://${lucyOn}:4173/api/ros` });
    localStorage.clear();
    drivingSource({ car: false, browser: true });
    if (plugged) await plug(plugged);
    const status = { controller, controls: CONTROLS, actions: [{ action: 'stop', input: 'button', label: 'Stop', hint: '' }] } as unknown as GamepadStatus;
    let view = await render(React.createElement(GamepadSettings, { status, pad: { joints: [], isSending: false, fine: false } }));
    t.after(async () => {
        await view.unmount();
        await ros.setConnection('disconnected');
        Reflect.deleteProperty(navigator, 'getGamepads');
    });
    const click = (selector: string) => act(async () => view.container.querySelector<HTMLElement>(selector)!.click());
    return {
        ros, plug,
        reopen: async () => {
            await view.unmount();
            view = await render(React.createElement(GamepadSettings, { status, pad: { joints: [], isSending: false, fine: false } }));
        },
        text: () => view.container.textContent!,
        source: () => view.container.querySelector<HTMLInputElement>('input[type="radio"]:checked')?.value,
        button: (label: string) => [...view.container.querySelectorAll('button')].find((button) => button.textContent === label),
        drawing: () => view.container.querySelector('svg[aria-label$="gamepad"], svg[aria-label^="Raw"]')?.getAttribute('aria-label'),
        choose: (source: string) => click(`input[value="${source}"]`),
        click,
        clickText: (label: string) => act(async () => {
            [...view.container.querySelectorAll('button')].find((button) => button.textContent === label)!.click();
        }),
        chooseLayout: async (name: string) => {
            const select = view.container.querySelector<HTMLElement>('.ant-select')!;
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

test('the window opens on the gamepad that sends, the one of this device first', async (t) => {
    const page = await openWindow(t, { plugged: DUALSENSE });
    await page.robotGamepad();
    assert.equal(page.source(), 'browser');
    assert.deepEqual(page.sent(), []);
});

test('the window never goes to the other gamepad by itself', async (t) => {
    const page = await openWindow(t);
    await page.robotGamepad();
    await page.plug(DUALSENSE);
    assert.equal(page.source(), 'car');
    await page.choose('browser');
    await page.plug(null);
    await page.robotGamepad();
    assert.equal(page.source(), 'browser');
    assert.match(page.text(), /No gamepad yet/);
});

test('the choice applies at the click, without Save, and is still there when the window opens again', async (t) => {
    const page = await openWindow(t, { plugged: DUALSENSE });
    await page.choose('car');
    assert.equal(chosenSource(), 'car');
    await page.reopen();
    await page.robotGamepad();
    assert.equal(page.source(), 'car');
    assert.equal(page.button('Save')!.disabled, true);
});

test('the chosen gamepad says when it is absent, and the other one does not take its place', async (t) => {
    const page = await openWindow(t, { plugged: DUALSENSE });
    await page.choose('car');
    assert.match(page.text(), /Robot \(host\), no gamepad/);
    await page.robotGamepad();
    assert.doesNotMatch(page.text(), /no gamepad/);
    await page.choose('browser');
    await page.plug(null);
    assert.match(page.text(), /Web browser \(this device\), press a button/);
    assert.equal(drivingSource({ car: true, browser: false }), 'browser');
});

test('without a choice, the connected gamepad drives until it goes', () => {
    localStorage.clear();
    assert.equal(drivingSource({ car: true, browser: false }), 'car');
    assert.equal(drivingSource({ car: true, browser: true }), 'car');
    assert.equal(drivingSource({ car: false, browser: true }), 'browser');
    assert.equal(drivingSource({ car: true, browser: true }), 'browser');
    assert.equal(drivingSource({ car: false, browser: false }), 'browser');
});

for (const lucyOn of ['localhost', '127.0.0.1', '[::1]']) {
    test(`on the computer that runs Lucy, at ${lucyOn}, both choices know the gamepad`, async (t) => {
        const page = await openWindow(t, { lucyOn });
        assert.match(page.text(), /^Robot \(host\)Web browser \(this device\)/);
        await page.robotGamepad();
        await page.plug(DUALSENSE);
        assert.equal(page.source(), 'car');
        assert.match(page.drawing()!, /PlayStation/);
        await page.choose('browser');
        assert.match(page.drawing()!, /PlayStation/);
    });
}

test('there, a gamepad that only the browser reads opens on the web browser', async (t) => {
    const page = await openWindow(t, { lucyOn: 'localhost' });
    await page.plug(XBOX);
    assert.equal(page.source(), 'browser');
    assert.match(page.drawing()!, /Xbox/);
});

test('opening GAMEPAD leaves the source to the gamepad that drives', async (t) => {
    const page = await openWindow(t, { plugged: DUALSENSE });
    await page.robotGamepad();
    assert.equal(page.source(), 'browser');
    const second = await render(React.createElement(GamepadSettings, { status: { controller: 'xbox', controls: CONTROLS } as unknown as GamepadStatus }));
    t.after(second.unmount);
    assert.equal(second.container.querySelector<HTMLInputElement>('input[type="radio"]:checked')!.value, 'browser');
});

test('coming back to the page leaves the source to the gamepad of the robot, until it is silent', async (t) => {
    const page = await openWindow(t);
    await page.robotGamepad();
    await page.plug(DUALSENSE);
    await page.reopen();
    assert.equal(page.source(), 'car');
    await act(async () => wait(1100));
    assert.equal(page.source(), 'browser');
});

test('a source chosen by hand stays when a gamepad comes or goes', async (t) => {
    const page = await openWindow(t, { plugged: DUALSENSE });
    await page.choose('car');
    await page.plug(null);
    await page.plug(DUALSENSE);
    assert.equal(page.source(), 'car');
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

test('a gamepad unplugged during a rebind does not let the one of the robot answer with an input it already holds', async (t) => {
    const page = await openWindow(t, { plugged: DUALSENSE });
    const holding = (...held: number[]) => ({ ...REST, buttons: REST.buttons.map((_, i) => Number(held.includes(i))) });
    await page.robotGamepad(holding(3));
    assert.equal(page.source(), 'browser');
    await page.click('button[aria-label="Rebind Stop"]');
    await page.plug(null);
    await page.robotGamepad(holding(3));
    assert.equal(page.source(), 'car');
    assert.match(page.text(), /Press a button\.\.\./);
    await page.robotGamepad(holding(3, 7));
    assert.doesNotMatch(page.text(), /Press a button\.\.\./);
});

test('a click on the gamepad taken by itself is a choice too', async (t) => {
    const page = await openWindow(t);
    await page.robotGamepad();
    assert.equal(page.source(), 'car');
    assert.equal(chosenSource(), null);
    await page.choose('car');
    assert.equal(chosenSource(), 'car');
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

test('a Sony or an Xbox gamepad is drawn as itself, and raw values stay raw', async (t) => {
    assert.equal(drawnLayout('xbox', 'Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 09cc)'), 'playstation');
    assert.equal(drawnLayout('xbox', '054c-0ce6-DualSense Wireless Controller'), 'playstation');
    assert.equal(drawnLayout('xbox', 'DUALSHOCK 4 Wireless Controller (STANDARD GAMEPAD)'), 'playstation');
    assert.equal(drawnLayout('playstation', 'Xbox Wireless Controller (STANDARD GAMEPAD)'), 'xbox');
    assert.equal(drawnLayout('xbox', XBOX), 'xbox');
    assert.equal(drawnLayout('playstation', XBOX), 'xbox');
    assert.equal(drawnLayout('playstation', 'Logitech Gamepad F710'), 'playstation');
    assert.equal(drawnLayout('generic', DUALSENSE), 'generic');
    const page = await openWindow(t);
    await page.plug(DUALSENSE, '');
    assert.match(page.drawing()!, /Xbox/);
});

test('the DualSense panel and Vibrate stay whichever source is chosen', async (t) => {
    const page = await openWindow(t, { plugged: DUALSENSE });
    for (const source of ['browser', 'car']) {
        await page.choose(source);
        await page.robotGamepad();
        assert.match(page.text(), /touchpad, motion and lights/);
        assert.ok(page.button('Vibrate'));
    }
    await page.plug(XBOX);
    assert.doesNotMatch(page.text(), /touchpad/);
});

function supportHid(t: TestContext) {
    const hid = Object.assign(new EventTarget(), { getDevices: async () => [], requestDevice: async () => [] });
    Object.defineProperty(navigator, 'hid', { configurable: true, value: hid });
    t.after(() => Reflect.deleteProperty(navigator, 'hid'));
}

test('the DualSense can be connected before any press on the computer that runs Lucy', async (t) => {
    supportHid(t);
    const here = await openWindow(t, { lucyOn: 'localhost' });
    assert.ok(here.button('Connect the DualSense'));
    await here.robotGamepad();
    assert.ok(here.button('Connect the DualSense'));
});

test('elsewhere it can be too, unless the gamepad is on the computer that runs Lucy', async (t) => {
    supportHid(t);
    const away = await openWindow(t);
    assert.ok(away.button('Connect the DualSense'));
    await away.robotGamepad();
    assert.equal(away.button('Connect the DualSense'), undefined);
});
