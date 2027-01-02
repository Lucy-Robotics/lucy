import '@panel-test/withoutMessageChannel.ts';
import { act, render, wait } from '@panel-test/react-harness.ts';
import { test, type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import gamepad from '../index.tsx';
import { joyFromGamepad } from '../joyFromGamepad.ts';
import { phoneAddress } from '../phoneAddress.ts';
import { joyFromTouches, lift, NO_TOUCH, press, slide } from '../touchJoy.ts';

let hidden = false;
Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden });
Element.prototype.getBoundingClientRect = () => ({ left: 0, top: 0, right: 100, width: 100, height: 100 }) as DOMRect;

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
    { action: 'reverse', input: 'axis', label: 'Reverse', hint: '' },
    { action: 'steering', input: 'axis', label: 'Steering', hint: '' },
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
    assert.deepEqual(joyFromTouches(NO_TOUCH, { deadman: LB }), REST);
    const real = joyFromGamepad({ mapping: 'standard', axes: [0, 0, 0, 0], buttons: Array(17).fill({ pressed: false, value: 0 }) });
    assert.deepEqual(joyFromTouches(NO_TOUCH, { deadman: LB }), real);
});

const at = (throttle: number) => ({ throttle, steering: 0 });

test('the sticks are up and left positive', () => {
    const touches = press(stick({ throttle: 1, steering: -0.5 }), 2, { stick: 2 }, { throttle: -1, steering: 1 });
    assert.deepEqual(joyFromTouches(touches, { deadman: LB }).axes, [-0.5, 1, 1, -1, 0, 0]);
});

test('a trigger is not pulled where the finger lands, only by sliding down from there', () => {
    const pulled = (landed: number, now: number) =>
        0 - joyFromTouches(slide(press(NO_TOUCH, 1, { trigger: 5 }, at(landed)), 1, at(now)), { deadman: LB }).axes[5];
    assert.deepEqual([-1, 0, 1].map((landed) => pulled(landed, landed)), [0, 0, 0]);
    assert.deepEqual([pulled(0, -0.25), pulled(1, 0.5), pulled(1, 0), pulled(1, -1)], [0.25, 0.5, 1, 1]);
    assert.equal(pulled(0, 1), 0);
});

test('a finger on a stick or a trigger holds the deadman of the mapping, a button alone does not', () => {
    assert.equal(joyFromTouches(stick(), { deadman: LB }).buttons[LB], 1);
    assert.equal(joyFromTouches(stick(), { deadman: 5 }).buttons[5], 1);
    assert.equal(joyFromTouches(stick(), { deadman: 20 }).buttons[20], 1);
    assert.equal(joyFromTouches(press(NO_TOUCH, 1, { trigger: 4 }, CENTER), { deadman: LB }).buttons[LB], 1);
    assert.deepEqual(joyFromTouches(press(NO_TOUCH, 1, { button: 1 }, CENTER), { deadman: LB }).buttons.flatMap((on, i) => (on ? [i] : [])), [1]);
});

test('the deadman is released with the last finger, and a released finger does not come back by sliding', () => {
    const both = press(stick(), 2, { trigger: 5 }, CENTER);
    const one = lift(both, 1);
    assert.equal(joyFromTouches(one, { deadman: LB }).buttons[LB], 1);
    const none = lift(one, 2);
    assert.deepEqual(joyFromTouches(none, { deadman: LB }), REST);
    assert.equal(slide(none, 1, { throttle: 1, steering: 1 }), none);
});

test('the address for the phone is unknown on localhost', () => {
    assert.equal(phoneAddress(new URL('http://localhost:4004/')), null);
    assert.equal(phoneAddress(new URL('http://127.0.0.1:4004/')), null);
    assert.equal(phoneAddress(new URL('http://192.168.1.20:4004/')), 'http://192.168.1.20:4004/controller');
});

const published: Record<string, number>[] = [];
let goals: Record<string, number> = {};
const joint = (name: string) => ({
    name, currentValue: goals[name], targetValue: goals[name], actualValue: goals[name], minValue: 0, maxValue: 2, type: 'revolute' as const, category: 'arm',
});

let setSending: (sending: boolean) => void;
function Page({ sending }: { sending: boolean }) {
    const [isSending, set] = React.useState(sending);
    const [, redraw] = React.useState(0);
    setSending = set;
    const move = (pose: Record<string, number>) => {
        goals = { ...goals, ...pose };
        redraw((count) => count + 1);
    };
    const { railItem, window: settings } = gamepad.useWindow({
        isSending,
        joints: Object.keys(goals).map(joint),
        drivingReasons: [],
        loadPose: move,
        publishPose: (pose) => { published.push(pose); move(pose); },
        moveJointFraction: () => {},
    });
    return React.createElement(React.Fragment, null, React.createElement('button', { 'data-rail': true, onClick: railItem.onClick }), settings);
}

type Phone = false | 'landscape' | 'portrait';

async function openWindow(t: TestContext, sending: boolean, phone: Phone = false, status: object = STATUS, url = 'ws://10.9.8.7:4173/api/ros', path = '/') {
    const matchMedia = window.matchMedia;
    const list = { addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} };
    window.matchMedia = ((query: string) => ({ ...list, matches: !!phone && ['(pointer: coarse)', `(orientation: ${phone})`].includes(query) })) as unknown as typeof matchMedia;
    const ros = fakeRosConnection();
    Object.assign(ros.bridge, { url });
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, { initialEntries: [path] }, React.createElement(Page, { sending })));
    t.after(async () => {
        await page.unmount();
        await ros.setConnection('disconnected');
        window.matchMedia = matchMedia;
    });
    await ros.receive(STATUS_TOPIC, status);
    const rail = () => act(async () => page.container.querySelector<HTMLButtonElement>('[data-rail]')!.click());
    if (path === '/') await rail();
    return { ros, rail };
}

async function openGamepad(t: TestContext, sending: boolean, phone: Phone = false, status: object = STATUS) {
    const { ros, rail } = await openWindow(t, sending, phone, status);
    const choose = (name: string) => act(async () => {
        [...document.querySelectorAll('label')].find((label) => label.textContent === name)!.querySelector('input')!.click();
    });
    if (!phone) await choose('On-screen gamepad');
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
    await pointer('pointermove', 'RT', 2, 50, 100);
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
    ['another source', ({ choose }) => choose('Robot (host)')],
    ['a closed window', ({ rail }) => rail()],
    ['a lost control', () => act(async () => setSending(false))],
    ['a robot that disarms', ({ ros }) => ros.receive(STATUS_TOPIC, { ...STATUS, enabled: false })],
];

for (const [reason, release] of RELEASES) {
    test(`${reason} releases a held trigger, which does not come back by itself`, async (t) => {
        const page = await openGamepad(t, true);
        await page.pointer('pointerdown', 'RT', 1, 50, 0);
        await page.pointer('pointermove', 'RT', 1, 50, 100);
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
        if (document.querySelector('[aria-label^="RT"]')) await page.pointer('pointermove', 'RT', 1, 50, 100);
        await act(() => wait(60));
        page.joys().slice(stopped).forEach(atRest);
    });
}

test('without control the drawn gamepad shows its values and sends nothing', async (t) => {
    const { joys, pointer } = await openGamepad(t, false);
    await pointer('pointerdown', 'B:', 1);
    assert.equal(document.querySelector('[aria-label^="B:"]')!.getAttribute('data-on'), 'true');
    await pointer('pointerdown', 'RT', 2, 50, 0);
    await pointer('pointermove', 'RT', 2, 50, 100);
    await act(() => wait(120));
    assert.deepEqual(joys(), []);
    assert.equal(document.querySelector('[aria-label="State"]')!.textContent, 'Take control to drive.');
});

test('a finger held while control is taken does not drive', async (t) => {
    const { joys, pointer } = await openGamepad(t, false);
    await pointer('pointerdown', 'RT', 1, 50, 0);
    await pointer('pointermove', 'RT', 1, 50, 100);
    await act(async () => setSending(true));
    await pointer('pointermove', 'RT', 1, 50, 100);
    await act(() => wait(60));
    assert.ok(joys().length > 0);
    joys().forEach(atRest);
});

const phonePage = () => document.querySelector<HTMLElement>('[role="dialog"][aria-label="On-screen gamepad"]');

test('on a phone GAMEPAD opens the gamepad on the whole page, and its cross goes back to the window', async (t) => {
    const { choose, joys, pointer } = await openGamepad(t, true, 'landscape');
    assert.equal(phonePage()!.style.touchAction, 'none');
    assert.equal(document.querySelector('.lucy-movable-modal'), null);
    await pointer('pointerdown', 'RT', 1, 50, 0);
    await pointer('pointermove', 'RT', 1, 50, 100);
    await act(async () => phonePage()!.querySelector<HTMLButtonElement>('button[aria-label="Back to the panel"]')!.click());
    assert.equal(phonePage(), null);
    assert.ok(document.querySelector('.lucy-movable-modal'));
    atRest(joys().at(-1)!);
    await choose('On-screen gamepad');
    assert.ok(phonePage());
    assert.equal(document.querySelector('.lucy-movable-modal'), null);
});

test('on a phone with a gamepad plugged in, GAMEPAD opens the window', async (t) => {
    const pad = { id: 'pad', mapping: 'standard', connected: true, axes: [0, 0, 0, 0], buttons: Array(17).fill({ pressed: false, value: 0 }) };
    Object.defineProperty(navigator, 'getGamepads', { configurable: true, value: () => [pad] });
    Object.assign(globalThis, { requestAnimationFrame: () => 0, cancelAnimationFrame: () => {} });
    t.after(() => {
        Reflect.deleteProperty(navigator, 'getGamepads');
        window.dispatchEvent(new window.Event('gamepaddisconnected'));
    });
    await openWindow(t, true, 'landscape');
    assert.equal(phonePage(), null);
    assert.ok(document.querySelector('.lucy-movable-modal'));
});

test('on a phone held upright the gamepad lies on its side, and so do the directions of the fingers', async (t) => {
    const { joys, pointer } = await openGamepad(t, true, 'portrait');
    await pointer('pointerdown', 'Left stick', 1, 50, 100);
    await pointer('pointerdown', 'RT', 2, 100, 50);
    await pointer('pointermove', 'RT', 2, 50, 50);
    await act(() => wait(60));
    const { axes } = joys().at(-1)!;
    assert.deepEqual([axes[0], axes[1] + 0, axes[5]], [-1, 0, -0.5]);
});

test('each drawn control names the actions of the robot', async (t) => {
    await openGamepad(t, true);
    assert.match(document.querySelector('[aria-label^="RT"]')!.textContent!, /Throttle/);
    assert.match(document.querySelector('[aria-label^="B:"]')!.textContent!, /Boost/);
});

const sources = () => [...document.querySelectorAll<HTMLInputElement>('.lucy-movable-modal input[type="radio"]')].map(({ value }) => value);

test('on the computer that runs Lucy, the on-screen gamepad is offered too', async (t) => {
    await openWindow(t, true, false, STATUS, 'ws://localhost:4173/api/ros');
    assert.deepEqual(sources(), ['car', 'browser', 'screen']);
});

const ARM = {
    controller: 'xbox', speed_scale: 1,
    actions: [
        { action: 'deadman', input: 'button', label: 'Deadman', hint: '', required: true },
        { action: 'stop', input: 'button', label: 'Stop', hint: '' },
        { action: 'roll_left', input: 'button', label: 'Roll left', hint: '', joint: 'Wrist', degrees_per_s: 30 },
        { action: 'elbow', input: 'axis', label: 'Elbow', hint: '', joint: 'Elbow', degrees_per_s: 30 },
        { action: 'jaw', input: 'axis', label: 'Jaw', hint: '', joint: 'Jaw', released_at: 'max' },
    ],
    controls: { deadman: LB, stop: 0, roll_left: 1, elbow: axis(1), jaw: axis(5) },
};

async function openArm(t: TestContext, sending = true, phone: Phone = 'landscape') {
    goals = { Elbow: 1, Wrist: 1, Jaw: 0.5 };
    published.length = 0;
    t.after(() => { goals = {}; });
    const opened = await openGamepad(t, sending, phone, ARM);
    await act(() => wait(120));
    return opened;
}
const near = (value: number, expected: number) => assert.ok(Math.abs(value - expected) < 1e-9, `${value} ${expected}`);

test('a finger on a stick moves an arm, which gets nothing on the topic of the cars', async (t) => {
    const { joys, pointer } = await openArm(t);
    await act(() => wait(120));
    assert.deepEqual(published, []);
    await pointer('pointerdown', 'Left stick', 1, 50, 0);
    await act(() => wait(120));
    assert.ok(goals.Elbow > 1);
    near(goals.Jaw, 0.5);
    assert.deepEqual(joys(), []);
});

test('the jaw stays where the finger leaves it, closes and opens from there', async (t) => {
    const { pointer } = await openArm(t);
    const slide = async (from: number, to: number) => {
        await pointer('pointerdown', 'RT', 1, 50, from);
        await act(() => wait(120));
        await pointer('pointermove', 'RT', 1, 50, to);
        await act(() => wait(120));
    };
    await pointer('pointerdown', 'RT', 1, 50, 0);
    await act(() => wait(120));
    near(goals.Jaw, 0.5);
    await slide(0, 100);
    near(goals.Jaw, 0);
    await pointer('pointerup', 'RT', 1);
    await act(() => wait(120));
    near(goals.Jaw, 0);
    await slide(100, 0);
    assert.ok(goals.Jaw > 1.9, `${goals.Jaw}`);
});

test('a button that moves a joint needs no second finger, and Stop wins over the other fingers', async (t) => {
    const { pointer } = await openArm(t);
    await pointer('pointerdown', 'B:', 1);
    await act(() => wait(120));
    assert.ok(goals.Wrist !== 1);
    await pointer('pointerdown', 'A:', 2);
    await act(() => wait(120));
    const { Wrist } = goals;
    await act(() => wait(120));
    assert.equal(goals.Wrist, Wrist);
});

const ARM_STOPS: [string, (page: Awaited<ReturnType<typeof openGamepad>>) => Promise<void>][] = [
    ['a lifted finger', ({ pointer }) => pointer('pointerup', 'Left stick', 1)],
    ['a cancelled touch', ({ pointer }) => pointer('pointercancel', 'Left stick', 1)],
    ['a window blur', () => act(async () => { window.dispatchEvent(new window.Event('blur')); })],
    ['a turned phone', () => act(async () => { window.dispatchEvent(new window.Event('resize')); })],
    ['a locked screen', () => showPage(true)],
    ['the cross', () => act(async () => phonePage()!.querySelector('button')!.click())],
    ['a lost control', () => act(async () => setSending(false))],
];

for (const [reason, stop] of ARM_STOPS) {
    test(`${reason} stops the arm, which does not start again by itself`, async (t) => {
        const page = await openArm(t);
        await page.pointer('pointerdown', 'Left stick', 1, 50, 0);
        await act(() => wait(120));
        assert.ok(goals.Elbow > 1);
        await stop(page);
        await act(() => wait(60));
        const { Elbow } = goals;
        if (hidden) await showPage(false);
        await act(async () => setSending(true));
        if (phonePage()) await page.pointer('pointermove', 'Left stick', 1, 50, 0);
        await act(() => wait(150));
        assert.equal(goals.Elbow, Elbow);
    });
}

test('only the controls that the robot uses are drawn', async (t) => {
    await openArm(t);
    const drawn = [...phonePage()!.querySelectorAll('[role="img"]:not(.anticon)')].map((control) => control.getAttribute('aria-label')!.split(/[ :]/)[0]);
    assert.deepEqual(drawn.sort(), ['A', 'B', 'LB', 'Left', 'RT']);
});

test('a robot without gamepad controls says so', async (t) => {
    const { ros } = await openArm(t);
    await ros.receive(STATUS_TOPIC, { ...ARM, actions: [] });
    assert.match(phonePage()!.textContent!, /This robot has no gamepad controls/);
});

test('the address opens the gamepad by itself, takes no control, and its cross shows the panel alone', async (t) => {
    await openWindow(t, false, 'landscape', ARM, undefined, '/controller');
    await act(() => wait(120));
    assert.ok(phonePage());
    assert.deepEqual(published, []);
    await act(async () => phonePage()!.querySelector<HTMLButtonElement>('button[aria-label="Back to the panel"]')!.click());
    assert.equal(phonePage(), null);
    assert.equal(document.querySelector('.lucy-movable-modal'), null);
});
