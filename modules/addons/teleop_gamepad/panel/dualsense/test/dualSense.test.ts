import '@panel-test/withoutMessageChannel.ts';
import { act, render } from '@panel-test/react-harness.ts';
import { test, type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import type { ControlPage } from '@panel/features/panelModules.ts';
import { DualSensePanel } from '../DualSensePanel.tsx';
import { isDualSenseId, type HidDevice } from '../dualSenseDevice.ts';
import { crc32, effectsReport } from '../dualsenseReport.ts';
import { readSensors, tilt } from '../sensorsReport.ts';
import { StiffR2 } from '../StiffR2.ts';
import gamepad from '../../index.tsx';
import { TEST_EFFECTS, withValue } from '../triggerEffects.ts';
import { GamepadSettings } from '../../GamepadSettings.tsx';
import type { GamepadStatus } from '../../gamepadNode.ts';
import { usePauseDrive } from '../../settingsOpen.ts';

const axis = { axis: 0, invert: false, deadzone: 0 };
const CONTROLS = { deadman: 9, throttle: axis, steering: axis, reverse: null, boost: null, speed_up: null, speed_down: null, stop: null, navigation_toggle: null };
const DUALSENSE_ID = 'DualSense Wireless Controller (STANDARD GAMEPAD Vendor: 054c Product: 0ce6)';

globalThis.requestAnimationFrame = (frame) => setTimeout(() => frame(0), 0) as unknown as number;
globalThis.cancelAnimationFrame = (frame) => clearTimeout(frame);

function inputReport({ start = 0, clicked = false } = {}) {
    const report = new DataView(new ArrayBuffer(start + 63));
    [32, 36].forEach((at) => report.setUint8(start + at, 0x80));
    if (clicked) report.setUint8(start + 9, 0x02);
    report.setInt16(start + 23, 8192, true);
    report.setInt16(start + 17, 1600, true);
    return report;
}

function touch(report: DataView, x: number, y: number, start = 0) {
    [0x01, x & 0xff, (x >> 8) | ((y & 0x0f) << 4), y >> 4].forEach((byte, i) => report.setUint8(start + 32 + i, byte));
    return report;
}

const ACTIONS = [{ action: 'stop', input: 'button', label: 'Stop', hint: '' }];

function plugDualSense(t: TestContext, { granted = true } = {}) {
    const sent: Uint8Array[] = [];
    const device = Object.assign(new EventTarget(), {
        opened: false, vendorId: 0x054c, productId: 0x0ce6, collections: [],
        open: async () => { device.opened = true; },
        sendReport: async (_: number, data: Uint8Array) => { sent.push(data); },
        receiveFeatureReport: async () => new DataView(new ArrayBuffer(41)),
    });
    let plugged = granted;
    const hid = Object.assign(new EventTarget(), { getDevices: async () => (plugged ? [device] : []), requestDevice: async () => [device] });
    const plug = (next: boolean) => act(async () => {
        plugged = next;
        hid.dispatchEvent(new Event(next ? 'connect' : 'disconnect'));
    });
    Object.defineProperty(navigator, 'hid', { configurable: true, value: hid });
    t.after(() => Reflect.deleteProperty(navigator, 'hid'));
    const report = (data: DataView) => act(async () => {
        device.dispatchEvent(Object.assign(new Event('inputreport'), { reportId: 0x01, data }));
        await new Promise((resolve) => requestAnimationFrame(resolve));
    });
    return { sent, report, plug, device, hid };
}

function Page({ isSending }: { isSending: boolean }) {
    const { railItem, window: settings } = gamepad.useWindow({ isSending } as ControlPage);
    return React.createElement(React.Fragment, null, React.createElement('button', { 'data-rail': true, onClick: railItem.onClick }), settings);
}

async function openPage(t: TestContext, { isSending = false, granted = true, opened = true } = {}) {
    Object.defineProperty(document, 'hidden', { configurable: true, value: false });
    const dualSense = plugDualSense(t, { granted });
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const mounted = await render(React.createElement(MemoryRouter, null, React.createElement(Page, { isSending })));
    await ros.receive('/lucy/teleop_gamepad/status', { controller: 'playstation', controls: CONTROLS, actions: ACTIONS });
    const toggle = () => act(async () => mounted.container.querySelector<HTMLButtonElement>('[data-rail]')!.click());
    if (opened) await toggle();
    t.after(async () => {
        await mounted.unmount();
        await ros.setConnection('disconnected');
        Reflect.deleteProperty(document, 'hidden');
    });
    return {
        ...dualSense, ros, toggle, unmount: mounted.unmount,
        container: document.querySelector<HTMLElement>('.lucy-movable-modal')!,
        control: (next: boolean) => mounted.rerender(React.createElement(MemoryRouter, null, React.createElement(Page, { isSending: next }))),
        lights: () => dualSense.sent.splice(0).filter((data) => data[1] & 0x04).map((data) => [...data.subarray(44, 47)]),
    };
}

const connectButton = ({ container }: { container: HTMLElement }) =>
    [...container.querySelectorAll('button')].find(({ textContent }) => textContent === 'Connect the DualSense');

const choose = (view: { container: HTMLElement }, group: string, label: string) => act(async () => {
    [...view.container.querySelectorAll<HTMLElement>(`[aria-label="${group}"] label`)]
        .find((option) => option.textContent === label)!.querySelector('input')!.click();
});

test('the sensors read the same over USB and over Bluetooth', () => {
    const usb = readSensors(0x01, touch(inputReport({ clicked: true }), 1000, 500))!;
    assert.deepEqual(usb.fingers, [{ x: 1000, y: 500 }]);
    assert.equal(usb.padPressed, true);
    assert.deepEqual(usb.acceleration, [0, 1, 0]);
    assert.deepEqual(usb.rotation, [0, 100, 0]);
    assert.deepEqual(readSensors(0x31, touch(inputReport({ start: 1, clicked: true }), 1000, 500, 1)), usb);
});

test('a Bluetooth report without sensors is ignored', () => {
    assert.equal(readSensors(0x01, new DataView(new ArrayBuffer(9))), null);
});

test('a controller lying flat has no tilt, and leans the way it is held', () => {
    assert.deepEqual(tilt([0, 1, 0]), { pitch: 0, roll: 0 });
    assert.equal(tilt([-0.5, 0.866, 0]).roll, 30);
    assert.equal(tilt([0, 0.866, -0.5]).pitch, 30);
});

test('the driving feedback leaves L2 and the player lights alone', () => {
    const { data } = effectsReport({ colour: [0, 255, 0], r2: 'free' }, false);
    assert.equal(data[0] & 0x08, 0);
    assert.equal(data[1] & 0x10, 0);
});

test('only a DualSense gets the DualSense view', () => {
    assert.equal(isDualSenseId(DUALSENSE_ID), true);
    assert.equal(isDualSenseId('DualSense Wireless Controller (STANDARD GAMEPAD)'), true);
    assert.equal(isDualSenseId('DualSense Edge Wireless Controller (STANDARD GAMEPAD)'), true);
    assert.equal(isDualSenseId('054c-0ce6-Wireless Controller'), true);
    assert.equal(isDualSenseId('DUALSHOCK 4 Wireless Controller (STANDARD GAMEPAD)'), false);
    assert.equal(isDualSenseId('Xbox 360 Controller (XInput STANDARD GAMEPAD)'), false);
});

test('without WebHID the panel only says where it works', async () => {
    const view = await render(React.createElement(DualSensePanel));
    assert.match(view.container.textContent!, /Chrome or Edge on localhost or https/);
    assert.equal(view.container.querySelector('button, svg'), null);
    await view.unmount();
});

test('a click connects the DualSense, then the touchpad shows the finger and the click', async (t) => {
    const view = await openPage(t, { granted: false });
    const { report } = view;
    await act(async () => connectButton(view)!.click());
    await report(touch(inputReport(), 1000, 500));
    assert.equal(view.container.querySelector('[data-finger]')!.getAttribute('cx'), '1000');
    assert.equal(view.container.querySelector('[aria-label="Touchpad pressed"]'), null);
    await report(inputReport({ clicked: true }));
    assert.equal(view.container.querySelector('[data-finger]'), null);
    assert.ok(view.container.querySelector('[aria-label="Touchpad pressed"]'));
});

test('a DualSense that does not open says so by the button, and closing the window of the browser says nothing', async (t) => {
    const view = await openPage(t, { granted: false });
    const { device, hid } = view;
    const { open } = device;
    const click = () => act(async () => connectButton(view)!.click());
    hid.requestDevice = async () => [];
    await click();
    assert.doesNotMatch(view.container.textContent!, /Not connected/);
    hid.requestDevice = async () => [device];
    device.open = async () => { throw new DOMException('Failed to open the device.', 'NotAllowedError'); };
    await click();
    assert.match(view.container.textContent!, /Connect the DualSense.*Not connected: another program may be using it/);
    device.open = open;
    await click();
    assert.ok(view.container.querySelector('[aria-label="Touchpad"]'));
});

test('the triggers and the lights follow the choices and are released on closing', async (t) => {
    const view = await openPage(t);
    const { sent } = view;
    await choose(view, 'L2', 'Click');
    await choose(view, 'R2', 'Stiff');
    await choose(view, 'Player lights', '1');
    const chosen = sent.at(-1)!;
    assert.deepEqual([chosen[21], chosen[10], chosen[43]], [0x25, 0x21, 0b00100]);
    await view.toggle();
    const released = sent.findLast((data) => data[0])!;
    assert.equal(released[0] & 0x0c, 0x0c);
    assert.deepEqual([released[21], released[10], released[43]], [0, 0, 0]);
});

test('closing the page frees the triggers', async (t) => {
    const page = await openPage(t);
    await choose(page, 'R2', 'Buzz');
    assert.equal(page.sent.at(-1)![10], 0x26);
    page.sent.length = 0;
    window.dispatchEvent(new window.Event('pagehide'));
    assert.ok(page.sent.some((data) => (data[0] & 0x0c) === 0x0c && data[10] === 0));
});

test('opening the panel leaves the lights and the triggers as they are until a setting is chosen', async (t) => {
    const view = await openPage(t);
    const { sent } = view;
    assert.ok(view.container.querySelector('[aria-label="Touchpad"]'));
    await view.toggle();
    assert.deepEqual(sent.filter((data) => data[0] || data[1] !== 0x04), []);
});

test('an unplugged DualSense leaves the panel, and comes back by itself', async (t) => {
    const view = await openPage(t);
    const { plug } = view;
    const touchpad = () => view.container.querySelector('[aria-label="Touchpad"]');
    assert.ok(touchpad());
    await plug(false);
    assert.equal(touchpad(), null);
    await plug(true);
    assert.ok(touchpad());
});

async function openVibration(t: TestContext, { canReset = true } = {}) {
    t.mock.timers.enable({ apis: ['setInterval'] });
    let now = 100_000;
    t.mock.method(performance, 'now', () => now);
    let played: (number | 'reset')[] = [];
    const pad = {
        id: DUALSENSE_ID, connected: true, mapping: 'standard', axes: [0, 0, 0, 0],
        buttons: Array.from({ length: 17 }, () => ({ pressed: true, value: 1 })),
        vibrationActuator: {
            playEffect: async (_: string, { strongMagnitude }: { strongMagnitude: number }) => { played.push(strongMagnitude); },
            reset: canReset ? async () => { played.push('reset'); } : undefined,
        },
    };
    let pads: object[] = [pad];
    Object.defineProperty(navigator, 'getGamepads', { configurable: true, value: () => pads });
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const showPage = (shown: boolean) => act(async () => {
        Object.defineProperty(document, 'hidden', { configurable: true, value: !shown });
        document.dispatchEvent(new window.Event('visibilitychange'));
    });
    await showPage(true);
    const view = await render(React.createElement(GamepadSettings, { pad: { joints: [], isSending: false, fine: false }, status: { controller: 'playstation', controls: CONTROLS, actions: ACTIONS } as unknown as GamepadStatus }));
    t.after(async () => {
        await view.unmount();
        await ros.setConnection('disconnected');
        Reflect.deleteProperty(navigator, 'getGamepads');
        Reflect.deleteProperty(document, 'hidden');
    });
    const button = () => [...view.container.querySelectorAll('button')].find(({ textContent }) => textContent === 'Vibrate' || textContent === 'Stop');
    return {
        ros, view, button, showPage,
        click: () => act(async () => button()!.click()),
        arrowRight: () => act(async () => {
            view.container.querySelector('[role="slider"][aria-label="Vibration strength"]')!
                .dispatchEvent(new window.KeyboardEvent('keydown', { key: 'ArrowRight', keyCode: 39, which: 39, bubbles: true }));
        }),
        wait: (ms: number) => act(async () => {
            for (let passed = 0; passed < ms; passed += 500) {
                now += 500;
                t.mock.timers.tick(500);
            }
        }),
        see: (visible: boolean) => act(async () => {
            pads = visible ? [pad] : [];
            await new Promise((resolve) => setTimeout(resolve, 20));
        }),
        since: () => {
            const heard = played;
            played = [];
            return heard;
        },
    };
}

test('vibrating goes on until Stop, follows the slider, and publishes nothing to the robot', async (t) => {
    const page = await openVibration(t);
    await page.wait(500);
    assert.deepEqual(page.since(), []);
    await page.click();
    await page.wait(3500);
    assert.equal(page.button()!.textContent, 'Stop');
    assert.deepEqual(page.since(), ['reset', 0.5]);
    await page.wait(500);
    assert.deepEqual(page.since(), ['reset', 0.5]);
    await page.arrowRight();
    assert.deepEqual(page.since(), ['reset', 0.6]);
    await page.click();
    await page.wait(5000);
    assert.equal(page.button()!.textContent, 'Vibrate');
    assert.deepEqual(page.since(), ['reset']);
    assert.deepEqual(page.ros.operations().filter((operation) => !operation.startsWith('subscribe')), []);
});

test('a hidden or closed page and a closed window stop the vibration', async (t) => {
    const page = await openVibration(t);
    await page.click();
    await page.showPage(false);
    await page.wait(5000);
    assert.deepEqual(page.since(), ['reset', 0.5, 'reset']);
    await page.showPage(true);
    assert.deepEqual(page.since(), ['reset', 0.5]);
    window.dispatchEvent(new window.Event('pagehide'));
    assert.deepEqual(page.since(), ['reset']);
    await page.wait(500);
    page.since();
    await page.view.unmount();
    assert.deepEqual(page.since(), ['reset']);
});

test('a browser without reset vibrates and stops without an error', async (t) => {
    const page = await openVibration(t, { canReset: false });
    await page.click();
    await page.click();
    assert.deepEqual(page.since(), [0.5]);
});

test('Vibrate waits, greyed, while the browser hides a connected DualSense', async (t) => {
    const { plug } = plugDualSense(t);
    const page = await openVibration(t);
    await page.click();
    await page.see(false);
    assert.equal(page.button()!.textContent, 'Vibrate');
    assert.equal(page.button()!.disabled, true);
    await page.see(true);
    assert.equal(page.button()!.disabled, false);
    assert.equal(page.button()!.textContent, 'Vibrate');
    await page.see(false);
    await plug(false);
    assert.equal(page.button(), undefined);
});

const BLUE = [0, 0, 255];
const GREEN = [0, 255, 65];

test('the light is blue when connected and green while this panel has control, the window closed', async (t) => {
    const page = await openPage(t, { opened: false });
    assert.deepEqual(page.lights(), [BLUE]);
    await page.control(true);
    assert.deepEqual(page.lights(), [GREEN]);
    await page.control(false);
    assert.deepEqual(page.lights(), [BLUE]);
    await page.control(true);
    page.lights();
    await page.plug(false);
    page.lights();
    await page.plug(true);
    assert.deepEqual(page.lights(), [GREEN]);
});

test('the light is never left green by a page that closes', async (t) => {
    const page = await openPage(t, { isSending: true, opened: false });
    assert.deepEqual(page.lights().at(-1), GREEN);
    window.dispatchEvent(new window.Event('pagehide'));
    assert.deepEqual(page.lights(), [BLUE]);
    await page.unmount();
    assert.deepEqual(page.lights(), [BLUE]);
});

test('the light is sent again when the page is shown, over what another program set', async (t) => {
    const page = await openPage(t, { isSending: true, opened: false });
    page.lights();
    const show = (hidden: boolean) => act(async () => {
        Object.defineProperty(document, 'hidden', { configurable: true, value: hidden });
        document.dispatchEvent(new window.Event('visibilitychange'));
    });
    await show(true);
    assert.deepEqual(page.lights(), []);
    await show(false);
    assert.deepEqual(page.lights(), [GREEN]);
});

test('the light is sent once more after the other programs have set theirs', async (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    const page = await openPage(t, { opened: false });
    await page.control(true);
    page.lights();
    await act(async () => t.mock.timers.tick(12_000));
    assert.deepEqual(page.lights(), [GREEN]);
    await act(async () => t.mock.timers.tick(60_000));
    assert.deepEqual(page.lights(), []);
});

test('the picker starts from the light of the moment, and its colour lasts as long as the window', async (t) => {
    const page = await openPage(t, { isSending: true });
    const picker = page.container.querySelector<HTMLInputElement>('input[type="color"]')!;
    assert.equal(picker.value, '#00ff41');
    page.lights();
    await act(async () => {
        Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')!.set!.call(picker, '#ff00aa');
        picker.dispatchEvent(new window.Event('input', { bubbles: true }));
    });
    assert.deepEqual(page.lights(), [[255, 0, 170]]);
    await page.control(false);
    assert.deepEqual(page.lights(), [[255, 0, 170]]);
    await page.toggle();
    assert.deepEqual(page.lights(), [BLUE]);
});

test('a message for the lights leaves the triggers alone', () => {
    const { data } = effectsReport({ colour: [0, 255, 65] }, false);
    assert.deepEqual([data[0], data[1]], [0, 0x04]);
});

test('each trigger effect is written as the firmware reads it', () => {
    const bytes = (id: string, ...values: number[]) => TEST_EFFECTS.find((effect) => effect.id === id)!.bytes(...values);
    assert.deepEqual(bytes('stiff', 9, 1), [0x21, 0x00, 0x02, 0, 0, 0, 0]);
    assert.deepEqual(bytes('stiff', 0, 8), [0x21, 0xff, 0x03, 0xff, 0xff, 0xff, 0x3f]);
    assert.deepEqual(bytes('click', 2, 5, 8), [0x25, 0x24, 0x00, 7]);
    assert.deepEqual(bytes('bow', 0, 8, 1, 8), [0x22, 0x01, 0x01, 0b111000, 0]);
    assert.deepEqual(bytes('buzz', 8, 2, 30), [0x26, 0x00, 0x03, 0, 0, 0, 0b00001001, 0, 0, 30]);
});

test('the end of an effect stays after its start, whichever moves', () => {
    const click = TEST_EFFECTS.find(({ id }) => id === 'click')!;
    assert.deepEqual(withValue(click, [2, 5, 8], 0, 7), [7, 8, 8]);
    assert.deepEqual(withValue(click, [6, 8, 8], 1, 3), [2, 3, 8]);
    assert.deepEqual(withValue(click, [2, 5, 8], 2, 1), [2, 5, 1]);
});

test('a slider of the chosen effect is felt at once and moves its mark on the gauge', async (t) => {
    const page = await openPage(t);
    await page.ros.receiveMessage('/joy', { axes: [0, 0, 0, 0, 0, 0], buttons: Array(15).fill(0) });
    const marks = () => [...page.container.querySelectorAll('[data-mark]')].map((mark) => Number(mark.getAttribute('x')));
    assert.equal(page.container.querySelector('[aria-label="R2 start"]'), null);
    await choose(page, 'R2', 'Click');
    const before = marks();
    assert.equal(before.length, 2);
    await act(async () => {
        page.container.querySelector('[role="slider"][aria-label="R2 start"]')!
            .dispatchEvent(new window.KeyboardEvent('keydown', { key: 'ArrowRight', keyCode: 39, which: 39, bubbles: true }));
    });
    assert.deepEqual([...page.sent.at(-1)!.subarray(10, 14)], [0x25, 0x28, 0x00, 7]);
    assert.ok(marks()[0] > before[0]);
    await choose(page, 'R2', 'Free');
    assert.deepEqual(marks(), []);
    await choose(page, 'L2', 'Stiff');
    assert.equal(marks().length, 1);
    await page.plug(false);
    await page.plug(true);
    assert.deepEqual(marks(), []);
});

test('the DualSense light bar report sets the colour, over USB and over Bluetooth with its CRC', () => {
    const usb = effectsReport({ colour: [0, 255, 0], r2: 'free' }, false);
    assert.equal(usb.reportId, 0x02);
    assert.equal(usb.data.length, 47);
    assert.deepEqual([...usb.data.subarray(44, 47)], [0, 255, 0]);
    const bluetooth = effectsReport({ colour: [0, 255, 0], r2: 'free' }, true, 3);
    assert.equal(bluetooth.reportId, 0x31);
    assert.equal(bluetooth.data.length, 77);
    assert.equal(bluetooth.data[0], 0x30);
    assert.deepEqual([...bluetooth.data.subarray(46, 49)], [0, 255, 0]);
    const signed = new Uint8Array([0xa2, 0x31, ...bluetooth.data.subarray(0, 73)]);
    assert.equal(new DataView(bluetooth.data.buffer).getUint32(73, true), crc32(signed));
});

test('crc32 matches the standard check value', () => {
    assert.equal(crc32(new TextEncoder().encode('123456789')), 0xcbf43926);
});

test('R2 resists over its whole travel during boost and is free otherwise', () => {
    assert.deepEqual([...effectsReport({ colour: [0, 0, 0], r2: 'stiff' }, false).data.subarray(10, 13)], [0x01, 0, 255]);
    assert.deepEqual([...effectsReport({ colour: [0, 0, 0], r2: 'free' }, false).data.subarray(10, 13)], [0, 0, 0]);
    assert.deepEqual([...effectsReport({ colour: [0, 0, 0], r2: 'stiff' }, true).data.subarray(12, 15)], [0x01, 0, 255]);
});

test('opening GAMEPAD during a boost frees R2, and closing it makes R2 resist again', async (t) => {
    const { sent, device } = plugDualSense(t);
    const view = await render(React.createElement(StiffR2, { device: device as unknown as HidDevice, stiff: true }));
    t.after(view.unmount);
    const r2 = () => sent.splice(0).map((data) => data[10]);
    await act(async () => {});
    assert.deepEqual(r2(), [0x01]);
    const Paused = () => (usePauseDrive(true), null);
    const settings = await render(React.createElement(Paused));
    assert.deepEqual(r2(), [0]);
    await settings.unmount();
    assert.deepEqual(r2(), [0x01]);
});

test('leaving the page or the robot during a boost frees R2', async (t) => {
    const { sent, device } = plugDualSense(t);
    const view = await render(React.createElement(StiffR2, { device: device as unknown as HidDevice, stiff: true }));
    assert.equal(sent.at(-1)![10], 0x01);
    window.dispatchEvent(new window.Event('pagehide'));
    assert.equal(sent.at(-1)![10], 0);
    sent.length = 0;
    await view.unmount();
    assert.equal(sent.at(-1)?.[10], 0);
});

test('a trigger effect leaves the player lights alone, and no option looks chosen', async (t) => {
    const view = await openPage(t);
    assert.equal(view.container.querySelectorAll('[aria-label="Player lights"] input:checked').length, 0);
    await choose(view, 'R2', 'Stiff');
    const lights = () => view.sent.splice(0).filter((data) => data[1] & 0x10).map((data) => data[43]);
    assert.deepEqual(lights(), []);
    await choose(view, 'Player lights', 'Off');
    assert.deepEqual(lights(), [0]);
    await view.toggle();
    assert.deepEqual(lights(), []);
});

test('the DualSense is still followed once GAMEPAD is closed', async (t) => {
    const view = await openPage(t);
    await view.toggle();
    await view.plug(false);
    view.lights();
    await view.plug(true);
    assert.deepEqual(view.lights(), [BLUE]);
});
