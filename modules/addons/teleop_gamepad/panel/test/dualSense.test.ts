import '@panel-test/withoutMessageChannel.ts';
import { act, render } from '@panel-test/react-harness.ts';
import { test, type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { DualSensePanel } from '../DualSensePanel.tsx';
import { effectsReport, isDualSenseId } from '../dualsenseReport.ts';
import { readSensors, tilt } from '../sensorsReport.ts';
import { GamepadSettings } from '../GamepadSettings.tsx';
import { vibrate } from '../useBrowserGamepad.ts';
import { useGripFeel } from '../useGripFeel.ts';
import type { GamepadStatus } from '../gamepadNode.ts';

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
    const { report } = plugDualSense(t, { granted: false });
    const view = await render(React.createElement(DualSensePanel));
    await act(async () => view.container.querySelector('button')!.click());
    await report(touch(inputReport(), 1000, 500));
    assert.equal(view.container.querySelector('[data-finger]')!.getAttribute('cx'), '1000');
    assert.equal(view.container.querySelector('[aria-label="Touchpad pressed"]'), null);
    await report(inputReport({ clicked: true }));
    assert.equal(view.container.querySelector('[data-finger]'), null);
    assert.ok(view.container.querySelector('[aria-label="Touchpad pressed"]'));
    await view.unmount();
});

test('a DualSense that does not open says so by the button, and closing the window of the browser says nothing', async (t) => {
    const { device, hid } = plugDualSense(t, { granted: false });
    const { open } = device;
    const view = await render(React.createElement(DualSensePanel));
    const click = () => act(async () => view.container.querySelector('button')!.click());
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
    await view.unmount();
});

test('the triggers and the lights follow the choices and are released on closing', async (t) => {
    const { sent } = plugDualSense(t);
    const view = await render(React.createElement(DualSensePanel));
    await choose(view, 'L2', 'Click');
    await choose(view, 'R2', 'Stiff');
    await choose(view, 'Player lights', '1');
    const chosen = sent.at(-1)!;
    assert.deepEqual([chosen[21], chosen[10], chosen[43]], [0x25, 0x01, 0b00100]);
    await view.unmount();
    const released = sent.at(-1)!;
    assert.equal(released[0] & 0x0c, 0x0c);
    assert.deepEqual([released[21], released[10], released[43]], [0, 0, 0]);
});

test('opening the panel leaves the lights and the triggers as they are until a setting is chosen', async (t) => {
    const { sent } = plugDualSense(t);
    const view = await render(React.createElement(DualSensePanel));
    assert.ok(view.container.querySelector('[aria-label="Touchpad"]'));
    await view.unmount();
    assert.deepEqual(sent, []);
});

test('an unplugged DualSense leaves the panel, and comes back by itself', async (t) => {
    const { plug } = plugDualSense(t);
    const view = await render(React.createElement(DualSensePanel));
    const touchpad = () => view.container.querySelector('[aria-label="Touchpad"]');
    assert.ok(touchpad());
    await plug(false);
    assert.equal(touchpad(), null);
    await plug(true);
    assert.ok(touchpad());
    await view.unmount();
});

const axis = { axis: 0, invert: false, deadzone: 0 };
const CONTROLS = { deadman: 9, throttle: axis, steering: axis, reverse: null, boost: null, speed_up: null, speed_down: null, stop: null, navigation_toggle: null };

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
    const view = await render(React.createElement(GamepadSettings, { status: { controller: 'playstation', controls: CONTROLS } as unknown as GamepadStatus }));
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

test('the grip hardens R2 once per change besides the vibration, and frees it when the page closes', async (t) => {
    const { sent } = plugDualSense(t);
    const felt: number[] = [];
    const vibrationActuator = {
        reset: async () => { felt.push(0); },
        playEffect: async (_: string, { strongMagnitude }: { strongMagnitude: number }) => { felt.push(strongMagnitude); },
    };
    Object.defineProperty(navigator, 'getGamepads', { configurable: true, value: () => [{ id: 'DualSense Wireless Controller (STANDARD GAMEPAD)', connected: true, mapping: 'standard', axes: [], buttons: [], vibrationActuator }] });
    t.after(() => Reflect.deleteProperty(navigator, 'getGamepads'));
    let feel: (force: number) => void = () => {};
    const Feel = () => { feel = useGripFeel(); return null; };
    const view = await render(React.createElement(Feel));
    for (const force of [0, 0, 0.5, 0.5, 1]) feel(force);
    window.dispatchEvent(new window.Event('pagehide'));
    assert.deepEqual(sent.map((report) => [...report.slice(10, 13)]), [[0, 0, 0], [1, 0, 128], [1, 0, 255], [0, 0, 0]]);
    assert.deepEqual(sent.map((report) => [report[0], report[1], report[38]]), Array(4).fill([0x04, 0, 0]));
    assert.deepEqual(felt, [0, 0.5, 0, 1, 0]);
    vibrate(0.3);
    feel(0);
    assert.equal(felt.at(-1), 0.3);
    vibrate(0);
    await view.unmount();
});
