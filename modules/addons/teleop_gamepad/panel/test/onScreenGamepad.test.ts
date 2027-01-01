import '@panel-test/withoutMessageChannel.ts';
import { act, render, wait } from '@panel-test/react-harness.ts';
import { test, type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import type { ControlPage } from '@panel/features/panelModules.ts';
import gamepad from '../index.tsx';
import { joyFromGamepad } from '../joyFromGamepad.ts';
import { phoneAddress } from '../phoneAddress.ts';
import { joyFromTouches, lift, NO_TOUCH, press, slide } from '../touchJoy.ts';

let hidden = false;
Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden });
Element.prototype.getBoundingClientRect = () => ({ left: 0, top: 0, width: 100, height: 100 }) as DOMRect;

const LB = 9;
const STATUS_TOPIC = '/lucy/teleop_gamepad/status';
const PANEL_JOY = '/lucy/teleop_gamepad/panel_joy';
const axis = (index: number) => ({ axis: index, invert: false, deadzone: 0.08 });
const CONTROLS = {
    deadman: LB, throttle: axis(5), reverse: axis(4), steering: axis(0),
    boost: 1, speed_up: 3, speed_down: 2, stop: 0, navigation_toggle: null,
};
const ACTIONS = [
    { action: 'deadman', input: 'button', label: 'Deadman', hint: '', required: true },
    { action: 'boost', input: 'button', label: 'Boost', hint: '' },
    { action: 'throttle', input: 'axis', label: 'Throttle', hint: '' },
];
const STATUS = {
    actions: ACTIONS,
    enabled: true, max_speed: 4, max_reverse: 0.8, boost_speed: 4, max_steering: 0.34, speed_scale: 0.5,
    deadman: false, boosting: false, source: 'panel', controller: 'xbox', controls: CONTROLS,
};
const REST = { axes: Array(6).fill(0), buttons: Array(15).fill(0) };
type Joy = { axes: number[]; buttons: number[] };

const CENTER = { throttle: 0, steering: 0 };
const stick = (at = CENTER) => press(NO_TOUCH, 1, { stick: 0 }, at);

test('without a finger the drawn gamepad is at rest, in the size of a real one', () => {
    assert.deepEqual(joyFromTouches(NO_TOUCH, LB), REST);
    const real = joyFromGamepad({ mapping: 'standard', axes: [0, 0, 0, 0], buttons: Array(17).fill({ pressed: false, value: 0 }) });
    assert.deepEqual(joyFromTouches(NO_TOUCH, LB), real);
});

const at = (throttle: number) => ({ throttle, steering: 0 });

test('the sticks are up and left positive', () => {
    const touches = press(stick({ throttle: 1, steering: -0.5 }), 2, { stick: 2 }, { throttle: -1, steering: 1 });
    assert.deepEqual(joyFromTouches(touches, LB).axes, [-0.5, 1, 1, -1, 0, 0]);
});

test('a trigger is not pulled where the finger lands, only by sliding up from there', () => {
    const pulled = (landed: number, now: number) =>
        0 - joyFromTouches(slide(press(NO_TOUCH, 1, { trigger: 5 }, at(landed)), 1, at(now)), LB).axes[5];
    assert.deepEqual([-1, 0, 1].map((landed) => pulled(landed, landed)), [0, 0, 0]);
    assert.deepEqual([pulled(0, 0.25), pulled(-1, -0.5), pulled(-1, 0), pulled(-1, 1)], [0.25, 0.5, 1, 1]);
    assert.equal(pulled(0, -1), 0);
});

test('a finger on a stick or a trigger holds the deadman of the mapping, a button alone does not', () => {
    assert.equal(joyFromTouches(stick(), LB).buttons[LB], 1);
    assert.equal(joyFromTouches(stick(), 5).buttons[5], 1);
    assert.equal(joyFromTouches(stick(), 20).buttons[20], 1);
    assert.equal(joyFromTouches(press(NO_TOUCH, 1, { trigger: 4 }, CENTER), LB).buttons[LB], 1);
    assert.deepEqual(joyFromTouches(press(NO_TOUCH, 1, { button: 1 }, CENTER), LB).buttons.flatMap((on, i) => (on ? [i] : [])), [1]);
});

test('the deadman is released with the last finger, and a released finger does not come back by sliding', () => {
    const both = press(stick(), 2, { trigger: 5 }, CENTER);
    const one = lift(both, 1);
    assert.equal(joyFromTouches(one, LB).buttons[LB], 1);
    const none = lift(one, 2);
    assert.deepEqual(joyFromTouches(none, LB), REST);
    assert.equal(slide(none, 1, { throttle: 1, steering: 1 }), none);
});

test('the address for the phone is unknown on localhost', () => {
    assert.equal(phoneAddress(new URL('http://localhost:4004/')), null);
    assert.equal(phoneAddress(new URL('http://127.0.0.1:4004/')), null);
    assert.equal(phoneAddress(new URL('http://192.168.1.20:4004/')), 'http://192.168.1.20:4004');
});

let setSending: (sending: boolean) => void;
function Page({ sending }: { sending: boolean }) {
    const [isSending, set] = React.useState(sending);
    setSending = set;
    const { railItem, window: settings } = gamepad.useWindow({ isSending } as ControlPage);
    return React.createElement(React.Fragment, null, React.createElement('button', { 'data-rail': true, onClick: railItem.onClick }), settings);
}

async function openWindow(t: TestContext, sending: boolean, phone = false, status: object = STATUS, url = 'ws://10.9.8.7:4173/api/ros') {
    const matchMedia = window.matchMedia;
    const list = { addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} };
    window.matchMedia = ((query: string) => ({ ...list, matches: phone && query === '(pointer: coarse)' })) as unknown as typeof matchMedia;
    const ros = fakeRosConnection();
    Object.assign(ros.bridge, { url });
    await ros.setConnection('connected');
    const page = await render(React.createElement(Page, { sending }));
    t.after(async () => {
        await page.unmount();
        await ros.setConnection('disconnected');
        window.matchMedia = matchMedia;
    });
    await ros.receive(STATUS_TOPIC, status);
    const rail = () => act(async () => page.container.querySelector<HTMLButtonElement>('[data-rail]')!.click());
    await rail();
    return { ros, rail };
}

async function openGamepad(t: TestContext, sending: boolean, phone = false) {
    const { ros, rail } = await openWindow(t, sending, phone);
    const choose = (name: string) => act(async () => {
        [...document.querySelectorAll('label')].find((label) => label.textContent === name)!.querySelector('input')!.click();
    });
    await choose('On-screen gamepad');
    const joys = () => ros.publishedMessages(PANEL_JOY) as Joy[];
    const pointer = (type: string, control: string, pointerId: number, clientX = 50, clientY = 50) => act(async () => {
        const event = Object.assign(new window.MouseEvent(type, { bubbles: true, clientX, clientY }), { pointerId });
        document.querySelector(`[role="img"][aria-label^="${control}"]`)!.dispatchEvent(event);
    });
    return { ros, rail, choose, joys, pointer };
}

const atRest = (joy: Joy) => assert.deepEqual({ axes: joy.axes.map((value) => value + 0), buttons: joy.buttons }, REST);

test('two thumbs drive together and each control follows its own finger', async (t) => {
    const { joys, pointer } = await openGamepad(t, true);
    await act(() => wait(60));
    atRest(joys().at(-1)!);
    await pointer('pointerdown', 'LT', 9, 50, 100);
    await pointer('pointerup', 'LT', 9);
    await pointer('pointerdown', 'Left stick', 1, 0, 50);
    await pointer('pointerdown', 'RT', 2, 50, 50);
    await pointer('pointermove', 'RT', 2, 50, 25);
    await pointer('pointermove', 'Left stick', 1, 25, 50);
    await pointer('pointermove', 'Left stick', 7, 100, 50);
    await act(() => wait(60));
    assert.deepEqual([joys().at(-1)!.axes[0], joys().at(-1)!.axes[5], joys().at(-1)!.buttons[LB]], [0.5, -0.5, 1]);
    await pointer('pointerup', 'RT', 2);
    await act(() => wait(60));
    assert.deepEqual([joys().at(-1)!.axes[0], joys().at(-1)!.axes[5], joys().at(-1)!.buttons[LB]], [0.5, 0, 1]);
    await pointer('pointerup', 'Left stick', 1);
    await act(() => wait(60));
    atRest(joys().at(-1)!);
});

const showPage = (isHidden: boolean) => act(async () => {
    hidden = isHidden;
    document.dispatchEvent(new window.Event('visibilitychange'));
});

const RELEASES: [string, (page: Awaited<ReturnType<typeof openGamepad>>) => Promise<void>][] = [
    ['a cancelled touch', ({ pointer }) => pointer('pointercancel', 'RT', 1)],
    ['a lost capture', ({ pointer }) => pointer('lostpointercapture', 'RT', 1)],
    ['a window blur', () => act(async () => { window.dispatchEvent(new window.Event('blur')); })],
    ['a resize', () => act(async () => { window.dispatchEvent(new window.Event('resize')); })],
    ['a rotation', () => act(async () => { window.dispatchEvent(new window.Event('orientationchange')); })],
    ['a hidden page', () => showPage(true)],
    ['another source', ({ choose }) => choose('Plugged into the robot')],
    ['a closed window', ({ rail }) => rail()],
    ['a lost control', () => act(async () => setSending(false))],
    ['a robot that disarms', ({ ros }) => ros.receive(STATUS_TOPIC, { ...STATUS, enabled: false })],
];

for (const [reason, release] of RELEASES) {
    test(`${reason} releases a held trigger, which does not come back by itself`, async (t) => {
        const page = await openGamepad(t, true);
        await page.pointer('pointerdown', 'RT', 1, 50, 100);
        await page.pointer('pointermove', 'RT', 1, 50, 0);
        await act(() => wait(60));
        assert.deepEqual([page.joys().at(-1)!.axes[5], page.joys().at(-1)!.buttons[LB]], [-1, 1]);
        const before = page.joys().length;
        await release(page);
        await act(() => wait(60));
        const after = page.joys().slice(before);
        const released = after.findIndex((joy) => !joy.buttons[LB]);
        assert.ok(released >= 0 && released <= 1, `released after ${released} messages`);
        after.slice(released).forEach(atRest);

        const stopped = page.joys().length;
        if (hidden) await showPage(false);
        await act(async () => setSending(true));
        await page.ros.receive(STATUS_TOPIC, STATUS);
        if (document.querySelector('[aria-label^="RT"]')) await page.pointer('pointermove', 'RT', 1, 50, 0);
        await act(() => wait(60));
        page.joys().slice(stopped).forEach(atRest);
    });
}

test('without control the drawn gamepad shows its values and sends nothing', async (t) => {
    const { joys, pointer } = await openGamepad(t, false);
    await pointer('pointerdown', 'B:', 1);
    assert.equal(document.querySelector('[aria-label^="B:"]')!.getAttribute('data-on'), 'true');
    await pointer('pointerdown', 'RT', 2, 50, 100);
    await pointer('pointermove', 'RT', 2, 50, 0);
    await act(() => wait(120));
    assert.deepEqual(joys(), []);
    assert.equal(document.querySelector('[aria-label="State"]')!.textContent, 'Take control to drive.');
});

test('a finger held while control is taken does not drive', async (t) => {
    const { joys, pointer } = await openGamepad(t, false);
    await pointer('pointerdown', 'RT', 1, 50, 100);
    await pointer('pointermove', 'RT', 1, 50, 0);
    await act(async () => setSending(true));
    await pointer('pointermove', 'RT', 1, 50, 0);
    await act(() => wait(60));
    assert.ok(joys().length > 0);
    joys().forEach(atRest);
});

test('on a phone the gamepad covers the page, and its cross goes back to the window', async (t) => {
    const { joys, pointer } = await openGamepad(t, true, true);
    const layer = document.querySelector<HTMLElement>('[role="dialog"][aria-label="On-screen gamepad"]')!;
    assert.equal(layer.parentElement, document.body);
    assert.equal(layer.style.touchAction, 'none');
    await pointer('pointerdown', 'RT', 1, 50, 100);
    await pointer('pointermove', 'RT', 1, 50, 0);
    await act(async () => layer.querySelector<HTMLButtonElement>('button[aria-label="Close the on-screen gamepad"]')!.click());
    assert.equal(document.querySelector('[aria-label="On-screen gamepad"]'), null);
    assert.ok(document.querySelector('.lucy-movable-modal'));
    atRest(joys().at(-1)!);
});

test('each drawn control names the actions of the robot', async (t) => {
    await openGamepad(t, true);
    assert.match(document.querySelector('[aria-label^="RT"]')!.textContent!, /Throttle/);
    assert.match(document.querySelector('[aria-label^="B:"]')!.textContent!, /Boost/);
});

const sources = () => [...document.querySelectorAll('.lucy-movable-modal label')].map((label) => label.textContent);

test('an arm, which does not read the panel gamepad, does not offer the on-screen one', async (t) => {
    const { actions, controller, controls, speed_scale } = STATUS;
    await openWindow(t, true, false, { actions, controller, controls, speed_scale });
    assert.deepEqual(sources(), ['Plugged into the robot', 'Plugged into this device']);
});

test('on the computer that runs Lucy, the on-screen gamepad stays beside the only other one', async (t) => {
    await openWindow(t, true, false, STATUS, 'ws://localhost:4173/api/ros');
    assert.deepEqual(sources(), ['Plugged into this device', 'On-screen gamepad']);
    assert.equal(document.querySelector<HTMLInputElement>('input[type="radio"]:checked')!.value, 'browser');
});
