import '@panel-test/withoutMessageChannel.ts';
import { act, render, wait, waitFor } from '@panel-test/react-harness.ts';
import { mock, test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { JointControl } from '@panel/Components/ControlPage/JointControl.tsx';
import type { ControlPage } from '@panel/features/panelModules.ts';
import { TAKE_CONTROL_TOOLTIP, WheelDrive } from '../WheelDrive.tsx';
import { chooseSource } from '../gamepadSource.ts';
import module from '../index.tsx';
import { usePauseDrive } from '../settingsOpen.ts';
import { REST_AFTER_CONTROL_MS, TRIED_LINGER_MS } from '../usePanelDrive.ts';

// jsdom reports a hidden page unless told it is visual.
Object.defineProperty(document, 'hidden', { configurable: true, get: () => false });

const STATUS = { actions: [], enabled: false, max_speed: 1, max_reverse: 0.8, boost_speed: 4, speed_scale: 0.5, deadman: false, boosting: false };
const CONTROLS = {
    deadman: 5,
    throttle: { axis: 1, invert: false, deadzone: 0.05 },
    steering: { axis: 3, invert: false, deadzone: 0.05 },
    reverse: null, boost: null,
    speed_up: 3, speed_down: 2, stop: 1, navigation_toggle: null,
};
const DRIVING = { ...STATUS, enabled: true, max_steering: 0.34, controller: 'xbox', controls: CONTROLS, source: null };
const PANEL_JOY = '/lucy/teleop_gamepad/panel_joy';
type Joy = { axes: number[]; buttons: number[] };

const page = (isSending: boolean): ControlPage => ({
    isSending, joints: [], loadPose: () => {}, publishPose: () => {}, moveJointFraction: () => {},
});

async function renderWheelDrive(isSending: boolean, status: object = STATUS) {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const view = await render(React.createElement(WheelDrive, { params: {}, page: page(isSending) }));
    await ros.receive('/lucy/teleop_gamepad/status', status);
    const joys = () => ros.publishedMessages(PANEL_JOY) as Joy[];
    return { ros, view, joys };
}

const key = (type: 'keydown' | 'keyup', code: string, modifiers: KeyboardEventInit = {}) => act(async () => {
    window.dispatchEvent(new window.KeyboardEvent(type, { code, bubbles: true, ...modifiers }));
});

async function keyboardDriving() {
    const harness = await renderWheelDrive(true, DRIVING);
    await act(() => wait(REST_AFTER_CONTROL_MS + 100));
    const rest = harness.joys().length;
    await key('keydown', 'KeyW');
    await act(() => wait(120));
    return { ...harness, joys: () => harness.joys().slice(rest) };
}

test('there is no Drive switch: the robot arms the drive when control is taken', async () => {
    const { ros, view } = await renderWheelDrive(true);
    assert.equal(view.container.querySelector('button[aria-label="Drive"]'), null);
    assert.match(view.container.textContent!, /Waiting for the robot to arm the drive/);
    await ros.receive('/lucy/teleop_gamepad/status', DRIVING);
    assert.doesNotMatch(view.container.textContent!, /Waiting for the robot to arm the drive/);
    await view.unmount();
});

test('the card opened after the gamepad window shows the speed without a new status', async () => {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const Window = () => { module.useWindow(page(false)); return null; };
    const window = await render(React.createElement(MemoryRouter, null, React.createElement(Window)));
    await ros.receive('/lucy/teleop_gamepad/status', DRIVING);
    const card = await render(React.createElement(WheelDrive, { params: {}, page: page(false) }));
    assert.match(card.container.textContent!, /Max speed 0\.5 m\/s/);
    await card.unmount();
    await window.unmount();
    const later = await render(React.createElement(WheelDrive, { params: {}, page: page(false) }));
    assert.match(later.container.textContent!, /Max speed -/);
    await later.unmount();
    await ros.setConnection('disconnected');
});

test('without control the card asks to take control and calls no service', async () => {
    const { ros, view } = await renderWheelDrive(false, DRIVING);
    assert.match(view.container.textContent!, /Take control to drive\./);
    await view.unmount();
    assert.deepEqual(ros.serviceCalls('/lucy/teleop_gamepad/enable'), []);
});

const hint = (view: { container: HTMLElement }) =>
    [...view.container.querySelectorAll<HTMLElement>('span')].find((span) => span.textContent === 'Take control to drive.')!;

test('without control a drive key turns the hint orange until the delay after its release', async () => {
    const { ros, view } = await renderWheelDrive(false, DRIVING);
    assert.equal(hint(view).style.color, '');
    mock.timers.enable({ apis: ['setTimeout'] });
    try {
        await key('keydown', 'KeyW');
        assert.equal(hint(view).style.color, 'var(--color-status-warning)');
        await key('keyup', 'KeyW');
        await act(async () => mock.timers.tick(TRIED_LINGER_MS - 100));
        assert.equal(hint(view).style.color, 'var(--color-status-warning)');
        await act(async () => mock.timers.tick(100));
        assert.equal(hint(view).style.color, '');
    } finally {
        mock.timers.reset();
    }
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('a key typed in a text field does not turn the hint orange', async () => {
    const { ros, view } = await renderWheelDrive(false, DRIVING);
    const input = document.createElement('input');
    document.body.appendChild(input);
    await act(async () => { input.dispatchEvent(new window.KeyboardEvent('keydown', { code: 'KeyW', bubbles: true })); });
    assert.equal(hint(view).style.color, '');
    input.remove();
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('a shortcut does not turn the hint orange, and forgets the key held before it', async () => {
    const { ros, view } = await renderWheelDrive(false, DRIVING);
    await key('keydown', 'KeyA', { metaKey: true });
    const afterShortcut = hint(view).style.color;
    mock.timers.enable({ apis: ['setTimeout'] });
    try {
        await key('keydown', 'KeyW');
        await key('keydown', 'KeyA', { metaKey: true });
        await act(async () => mock.timers.tick(TRIED_LINGER_MS));
    } finally {
        mock.timers.reset();
    }
    const afterHeldKey = hint(view).style.color;
    await view.unmount();
    await ros.setConnection('disconnected');
    assert.deepEqual({ afterShortcut, afterHeldKey }, { afterShortcut: '', afterHeldKey: '' });
});

test('pressing the pad without control turns the hint orange and publishes nothing', async () => {
    const { ros, view, joys } = await renderWheelDrive(false, DRIVING);
    const pad = view.container.querySelector('[aria-label="Drive pad"]')!;
    await act(async () => { pad.dispatchEvent(new window.MouseEvent('pointerdown', { bubbles: true })); });
    assert.equal(hint(view).style.color, 'var(--color-status-warning)');
    await act(async () => { pad.dispatchEvent(new window.MouseEvent('pointerup', { bubbles: true })); });
    await act(() => wait(120));
    assert.deepEqual(joys(), []);
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('hovering the pad without control explains it is read-only', async () => {
    const { ros, view } = await renderWheelDrive(false, DRIVING);
    assert.equal(TAKE_CONTROL_TOOLTIP, 'Read-only: Take control to drive.');
    const wrapper = view.container.querySelector('[aria-label="Drive pad"]')!.parentElement!.parentElement!;
    await act(async () => { wrapper.dispatchEvent(new window.MouseEvent('mouseover', { bubbles: true })); });
    assert.ok(await waitFor(() => document.body.textContent!.includes(TAKE_CONTROL_TOOLTIP)));
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('holding W publishes the deadman at 20 Hz and releasing it sends one released message', async () => {
    const { ros, view, joys } = await keyboardDriving();
    const held = joys();
    assert.ok(held.length >= 2 && held.every((joy) => joy.buttons[5] === 1));
    assert.ok(held[held.length - 1].axes[1] > 0);
    assert.match(view.container.textContent!, /Command 0\.(?!00)\d\d m\/s, 0\.0°/);
    await key('keyup', 'KeyW');
    const count = joys().length;
    assert.equal(joys()[count - 1].buttons[5], 0);
    await act(() => wait(120));
    assert.equal(joys().length, count);
    await view.unmount();
    await ros.setConnection('disconnected');
});

const commandLine = (view: { container: HTMLElement }) => view.container.querySelector<HTMLElement>('[aria-label="Command"]');

test('the command line stays in place: idle and dimmed when nothing is sent, live while driving', async () => {
    const { ros, view } = await renderWheelDrive(true, DRIVING);
    assert.equal(commandLine(view)!.textContent, 'Command 0.00 m/s, 0.0°');
    assert.ok(commandLine(view)!.classList.contains('ant-typography-secondary'));
    await key('keydown', 'KeyW');
    await act(() => wait(60));
    assert.match(commandLine(view)!.textContent!, /^Command 0\.(?!00)\d\d m\/s, 0\.0°$/);
    assert.ok(!commandLine(view)!.classList.contains('ant-typography-secondary'));
    await key('keyup', 'KeyW');
    assert.equal(commandLine(view)!.textContent, 'Command 0.00 m/s, 0.0°');
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('without control the hint takes the command slot', async () => {
    const { ros, view } = await renderWheelDrive(false, DRIVING);
    assert.equal(commandLine(view), null);
    assert.equal(hint(view).style.minHeight, '22px');
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('with control W drives and there is no keyboard switch', async () => {
    const { ros, view, joys } = await keyboardDriving();
    assert.equal(view.container.querySelector('[role="switch"]'), null);
    assert.doesNotMatch(view.container.textContent!, /Keyboard drive/);
    assert.ok(joys().length > 0 && joys().every((joy) => joy.buttons[5] === 1));
    await key('keyup', 'KeyW');
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('with control the pad frame stretches to the card so the circle keeps its size', async () => {
    const { ros, view } = await renderWheelDrive(true, DRIVING);
    const pad = view.container.querySelector<HTMLElement>('[aria-label="Drive pad"]')!;
    const sizes = [pad.parentElement!.style.width, pad.parentElement!.style.maxWidth, pad.style.width, pad.style.aspectRatio];
    await view.unmount();
    await ros.setConnection('disconnected');
    assert.deepEqual(sizes, ['100%', '316px', '100%', '1']);
});

test('W A S D sit around the pad, hidden from screen readers, and a held key lights its letter', async () => {
    const { ros, view } = await renderWheelDrive(true, DRIVING);
    const letters = () => [...view.container.querySelectorAll<HTMLElement>('span[aria-hidden="true"]')]
        .filter((span) => /^[WASD]$/.test(span.textContent!));
    const color = (letter: string) => letters().find((span) => span.textContent === letter)!.style.color;
    assert.deepEqual(letters().map((span) => span.textContent), ['W', 'A', 'S', 'D']);
    const idle = color('W');
    await key('keydown', 'ArrowLeft');
    assert.notEqual(color('A'), idle);
    assert.equal(color('W'), idle);
    await key('keyup', 'ArrowLeft');
    assert.equal(color('A'), idle);
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('the drag hint is gone once driving is allowed', async () => {
    const { ros, view } = await renderWheelDrive(true, DRIVING);
    assert.doesNotMatch(view.container.textContent!, /Drag the pad|Space stops|Waiting for the robot|Take control/);
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('taking control sends the deadman released for a moment, so the first key press drives', async () => {
    const { ros, view, joys } = await renderWheelDrive(true, DRIVING);
    await act(() => wait(REST_AFTER_CONTROL_MS + 100));
    const count = joys().length;
    assert.ok(count >= 2 && joys().every((joy) => joy.buttons[5] === 0));
    await act(() => wait(120));
    assert.equal(joys().length, count);
    await view.unmount();
    await ros.setConnection('disconnected');
});

/** W3C index of the button that is number 5 of game_controller_node, the deadman here. */
const GUIDE = 16;

test('a gamepad deadman held while taking control is never reported released, and choosing the one of the robot releases it', async () => {
    const buttons = Array.from({ length: 17 }, (_, i) => ({ pressed: i === GUIDE, value: i === GUIDE ? 1 : 0, touched: false }));
    const pad = { connected: true, id: 'pad', mapping: 'standard', axes: [0, 0, 0, 0], buttons };
    Object.defineProperty(navigator, 'getGamepads', { configurable: true, value: () => [pad] });
    globalThis.requestAnimationFrame = (frame) => setTimeout(frame, 16) as unknown as number;
    globalThis.cancelAnimationFrame = (id) => clearTimeout(id);
    try {
        const { ros, view, joys } = await renderWheelDrive(true, DRIVING);
        await act(() => wait(120));
        assert.ok(joys().length > 0 && joys().every((joy) => joy.buttons[5] === 1));
        await act(async () => chooseSource('car'));
        await act(() => wait(60));
        assert.equal(joys().at(-1)!.buttons[5], 0);
        await view.unmount();
        await ros.setConnection('disconnected');
    } finally {
        localStorage.clear();
        Reflect.deleteProperty(navigator, 'getGamepads');
        Reflect.deleteProperty(globalThis, 'requestAnimationFrame');
        Reflect.deleteProperty(globalThis, 'cancelAnimationFrame');
    }
});

test('a gamepad left aside for the one of the robot says so, without a warning on its layout', async () => {
    Object.defineProperty(navigator, 'getGamepads', { configurable: true, value: () => [{ connected: true, id: 'pad', mapping: '', axes: [0, 0], buttons: [] }] });
    globalThis.requestAnimationFrame = () => 0;
    globalThis.cancelAnimationFrame = () => {};
    const { ros, view } = await renderWheelDrive(true, DRIVING);
    Object.assign(ros.bridge, { url: 'ws://10.9.8.7:4173/api/ros' });
    try {
        await act(async () => chooseSource('car'));
        assert.ok(view.container.querySelector('[aria-label^="pad connected, not used"]'));
        assert.doesNotMatch(view.container.textContent!, /unknown layout/);
        await act(async () => chooseSource('browser'));
        assert.match(view.container.textContent!, /pad: unknown layout/);
    } finally {
        await view.unmount();
        await ros.setConnection('disconnected');
        localStorage.clear();
        Reflect.deleteProperty(navigator, 'getGamepads');
        Reflect.deleteProperty(globalThis, 'requestAnimationFrame');
        Reflect.deleteProperty(globalThis, 'cancelAnimationFrame');
    }
});

test('without a choice, the panel sends its gamepad only when the window would show it, and the keys always drive', async () => {
    let pads: object[] = [];
    const buttons = Array.from({ length: 17 }, (_, i) => ({ pressed: i === GUIDE, value: i === GUIDE ? 1 : 0, touched: false }));
    Object.defineProperty(navigator, 'getGamepads', { configurable: true, value: () => pads });
    globalThis.requestAnimationFrame = (frame) => setTimeout(frame, 16) as unknown as number;
    globalThis.cancelAnimationFrame = (id) => clearTimeout(id);
    localStorage.clear();
    const { ros, view, joys } = await renderWheelDrive(true, DRIVING);
    try {
        const robotGamepad = () => ros.receive('/joy', { axes: Array(6).fill(0), buttons: Array(15).fill(0) });
        const sendsDeadman = () => joys().at(-1)?.buttons[5] === 1;
        await robotGamepad();
        pads = [{ connected: true, id: 'pad', mapping: 'standard', axes: [0, 0, 0, 0], buttons }];
        await act(() => wait(60));
        await robotGamepad();
        await act(() => wait(120));
        assert.equal(joys().filter((joy) => joy.buttons[5] === 1).length, 0);
        await key('keydown', 'KeyW');
        assert.ok(await waitFor(sendsDeadman));
        await key('keyup', 'KeyW');
        assert.ok(await waitFor(() => !sendsDeadman()));
        assert.ok(await waitFor(sendsDeadman));
    } finally {
        await view.unmount();
        await ros.setConnection('disconnected');
        Reflect.deleteProperty(navigator, 'getGamepads');
        Reflect.deleteProperty(globalThis, 'requestAnimationFrame');
        Reflect.deleteProperty(globalThis, 'cancelAnimationFrame');
    }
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

test('a drive key let go on a joint slider stops the robot', async () => {
    const { ros, view, joys } = await keyboardDriving();
    const joint = { name: 'jaw', currentValue: 0, targetValue: 0, minValue: -1, maxValue: 1, type: 'revolute' as const, category: 'Head' };
    const card = await render(React.createElement(JointControl, { joint, onValueChange: () => {} }));
    try {
        await key('keydown', 'ArrowUp');
        await key('keyup', 'KeyW');
        assert.equal(joys().at(-1)!.buttons[CONTROLS.deadman], 1);
        await act(async () => {
            card.container.querySelector('.ant-slider-handle')!
                .dispatchEvent(new window.KeyboardEvent('keyup', { key: 'ArrowUp', code: 'ArrowUp', bubbles: true }));
        });
        await act(() => wait(120));
        assert.equal(joys().at(-1)!.buttons[CONTROLS.deadman], 0);
    } finally {
        await card.unmount();
        await view.unmount();
        await ros.setConnection('disconnected');
    }
});

test('a held drive key does not operate a control focused meanwhile, a new press does', async () => {
    const { ros, view, joys } = await keyboardDriving();
    const sent: number[] = [];
    const joint = { name: 'jaw', currentValue: 0, targetValue: 0, minValue: -1, maxValue: 1, type: 'revolute' as const, category: 'Head' };
    const card = await render(React.createElement(JointControl, { joint, onValueChange: (_: string, value: number) => sent.push(value) }));
    const jointSlider = card.container.querySelector<HTMLElement>('.ant-slider-handle')!;
    const angleBox = card.container.querySelector<HTMLElement>('.ant-input-number-input')!;
    const maxSpeed = view.container.querySelector<HTMLElement>('.ant-slider-handle')!;
    const arrowUp = (target: HTMLElement, type: 'keydown' | 'keyup', repeat = false) => act(async () => {
        target.dispatchEvent(new window.KeyboardEvent(type, { key: 'ArrowUp', code: 'ArrowUp', keyCode: 38, which: 38, repeat, bubbles: true, cancelable: true }));
    });
    try {
        await key('keyup', 'KeyW');
        for (const control of [jointSlider, angleBox, maxSpeed]) {
            await arrowUp(document.body, 'keydown');
            await act(async () => control.focus());
            for (let i = 0; i < 3; i++) await arrowUp(control, 'keydown', true);
            await act(() => wait(120));
            assert.deepEqual([sent, maxSpeed.getAttribute('aria-valuenow')], [[], '0.5']);
            assert.equal(joys().at(-1)!.buttons[CONTROLS.deadman], 1, 'the key still drives');
            await arrowUp(control, 'keyup');
            assert.equal(joys().at(-1)!.buttons[CONTROLS.deadman], 0);
        }
        for (const control of [jointSlider, angleBox, maxSpeed]) {
            await arrowUp(control, 'keydown');
            await arrowUp(control, 'keyup');
            await act(() => wait(20));
        }
        assert.equal(sent.length, 2);
        assert.equal(maxSpeed.getAttribute('aria-valuenow'), '0.6');
    } finally {
        await card.unmount();
        await view.unmount();
        await ros.setConnection('disconnected');
    }
});

const press = (target: HTMLElement, code: string, init: KeyboardEventInit = {}) => act(async () => {
    const keyCode = { ArrowUp: 38, ArrowDown: 40, Space: 32 }[code];
    target.dispatchEvent(new window.KeyboardEvent('keydown', { key: code === 'Space' ? ' ' : code, code, keyCode, which: keyCode, bubbles: true, cancelable: true, ...init }));
});

test('an arrow key that changes Max speed does not drive', async () => {
    const { ros, view, joys } = await keyboardDriving();
    const maxSpeed = view.container.querySelector<HTMLElement>('.ant-slider-handle')!;
    try {
        await key('keyup', 'KeyW');
        const count = joys().length;
        await press(maxSpeed, 'ArrowUp');
        for (let i = 0; i < 3; i++) await press(maxSpeed, 'ArrowUp', { repeat: true });
        await act(() => wait(120));
        assert.equal(joys().length, count);
        assert.equal(maxSpeed.getAttribute('aria-valuenow'), '0.9');
    } finally {
        await view.unmount();
        await ros.setConnection('disconnected');
    }
});

test('while a key drives, a key that slows down or stops reaches the robot whatever has the focus', async () => {
    const { ros, view, joys } = await keyboardDriving();
    const sent: number[] = [];
    const joint = { name: 'jaw', currentValue: 0, targetValue: 0, minValue: -1, maxValue: 1, type: 'revolute' as const, category: 'Head' };
    const card = await render(React.createElement(JointControl, { joint, onValueChange: (_: string, value: number) => sent.push(value) }));
    const controls = {
        jointSlider: card.container.querySelector<HTMLElement>('.ant-slider-handle')!,
        angleBox: card.container.querySelector<HTMLElement>('.ant-input-number-input')!,
        maxSpeed: view.container.querySelector<HTMLElement>('.ant-slider-handle')!,
        button: view.container.querySelector<HTMLElement>('.ant-card-extra button')!,
    };
    const last = () => joys().at(-1)!;
    const isDriving = () => last().buttons[CONTROLS.deadman] === 1;
    try {
        for (const [name, control] of Object.entries(controls)) {
            await key('keydown', 'KeyW');
            await act(() => wait(120));
            assert.ok(last().axes[CONTROLS.throttle.axis] > 0, name);
            await press(control, 'ArrowDown');
            await act(() => wait(120));
            assert.ok(Math.abs(last().axes[CONTROLS.throttle.axis]) < 0.001, `${name}: ArrowDown slows down`);
            await key('keyup', 'ArrowDown');
            assert.equal(isDriving(), true, name);
            await press(control, 'Space');
            assert.equal(isDriving(), false, `${name}: Space stops`);
            await key('keydown', 'KeyW');
            assert.equal(isDriving(), true, name);
            await press(control, 'MetaLeft', { metaKey: true });
            assert.equal(isDriving(), false, `${name}: Cmd stops, as it hides the release of the key`);
        }
        assert.deepEqual([sent, controls.maxSpeed.getAttribute('aria-valuenow')], [[], '0.5']);
    } finally {
        await card.unmount();
        await view.unmount();
        await ros.setConnection('disconnected');
    }
});

test('with no drive key held, a text field keeps Space', async () => {
    const { ros, view } = await renderWheelDrive(true, DRIVING);
    const input = document.body.appendChild(document.createElement('input'));
    const space = new window.KeyboardEvent('keydown', { code: 'Space', bubbles: true, cancelable: true });
    await act(async () => { input.dispatchEvent(space); });
    input.remove();
    await view.unmount();
    await ros.setConnection('disconnected');
    assert.equal(space.defaultPrevented, false);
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
    const { ros, view, joys } = await renderWheelDrive(false, DRIVING);
    assert.equal(view.container.querySelector('[aria-label="Drive pad"]')!.getAttribute('aria-disabled'), 'true');
    await key('keydown', 'KeyW');
    await act(() => wait(120));
    assert.deepEqual(joys(), []);
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('the card shows no readout rows, only the gamepad state in its header', async () => {
    const { ros, view } = await renderWheelDrive(true, DRIVING);
    assert.doesNotMatch(view.container.textContent!, /Speed|Steering|Battery|Computer gamepad|Following|Deadman|DualSense/);
    const icon = view.container.querySelector('.ant-card-extra button')!;
    assert.equal(icon.getAttribute('aria-label'), 'No gamepad, press a button to wake it');
    await view.unmount();
    await ros.setConnection('disconnected');
});

test('opening the gamepad settings stops the car and keeps the keys from driving it', async () => {
    const { view, joys } = await keyboardDriving();
    assert.equal(joys().at(-1)!.buttons[CONTROLS.deadman], 1);
    const Settings = () => { usePauseDrive(true); return null; };
    const settings = await render(React.createElement(Settings));
    assert.equal(joys().at(-1)!.buttons[CONTROLS.deadman], 0);
    const sent = joys().length;
    await key('keydown', 'KeyW');
    await act(() => wait(120));
    assert.equal(joys().length, sent);
    await settings.unmount();
    await view.unmount();
});
