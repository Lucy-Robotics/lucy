import '@panel-test/withoutMessageChannel.ts';
import { act, render } from '@panel-test/react-harness.ts';
import { test, type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import type { ControlPage } from '@panel/features/panelModules.ts';
import { savedCamera } from '@panel/Utils/camera.utils.ts';
import { RobotDescriptionHandler } from '@panel/Services/ros/handlers/RobotDescription.handler.ts';
import gamepad from '../index.tsx';
import { chooseSource, drivingSource } from '../gamepadSource.ts';
import { ARM_URDF } from './armUrdf.ts';
import { vibrate } from '../useBrowserGamepad.ts';
import { DRIVING_REASON, TICK_MS } from '../useJointDrive.ts';

const DEADMAN = 9;
const STOP = 0;
const FINE = 10;
const STATUS = {
    actions: [
        { action: 'deadman', input: 'button', label: 'Deadman', hint: '', required: true },
        { action: 'stop', input: 'button', label: 'Stop', hint: '' },
        { action: 'fine', input: 'button', label: 'Fine', hint: '' },
        { action: 'elbow', input: 'axis', label: 'Elbow', hint: '', joint: 'Elbow', degrees_per_s: 30 },
    ],
    controller: 'xbox',
    controls: { deadman: DEADMAN, stop: STOP, fine: FINE, elbow: { axis: 3, invert: false, deadzone: 0.15 } },
};
const joyOf = (stick: number, ...pressed: number[]) =>
    ({ axes: [0, 0, 0, stick, 0, 0], buttons: Array.from({ length: 15 }, (_, i) => Number(pressed.includes(i))) });

async function arm(t: TestContext, { drivingReasons = [] as string[] } = {}) {
    t.mock.timers.enable({ apis: ['setInterval', 'setTimeout'] });
    localStorage.removeItem('gamepadSource');
    drivingSource({ car: false, browser: true });
    let hidden = false;
    t.mock.getter(document, 'hidden', () => hidden);
    let now = 0;
    t.mock.method(performance, 'now', () => now);
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const published: Record<string, number>[] = [];
    const joint = { name: 'Elbow', currentValue: 0.5, targetValue: 0.5, actualValue: 0.48, minValue: -1, maxValue: 1, type: 'revolute' as const, category: 'arm' };
    const page: ControlPage = {
        isSending: true,
        joints: [joint],
        loadPose: (pose) => { joint.currentValue = pose.Elbow; },
        publishPose: (pose) => { published.push(pose); joint.actualValue = pose.Elbow - 0.02; },
        moveJointFraction: () => {},
        drivingReasons,
    };
    let reason: string | undefined;
    const Page = () => {
        const { drivingReason, railItem, window } = gamepad.useWindow(page);
        reason = drivingReason;
        return React.createElement('div', null, React.createElement('button', { 'data-rail': true, onClick: railItem.onClick }), window);
    };
    const element = () => React.createElement(MemoryRouter, null, React.createElement(Page));
    const view = await render(element());
    await ros.receive('/lucy/teleop_gamepad/status', STATUS);
    const ticks = (count: number) => act(async () => {
        for (let i = 0; i < count; i += 1) {
            now += TICK_MS;
            t.mock.timers.tick(TICK_MS);
        }
    });
    const send = async (joy: ReturnType<typeof joyOf>, count = 1) => {
        for (let i = 0; i < count; i += 1) {
            await ros.receiveMessage('/joy', joy);
            await ticks(1);
        }
    };
    const done = async () => {
        await view.unmount();
        await ros.setConnection('disconnected');
    };
    const hide = () => act(async () => {
        hidden = true;
        document.dispatchEvent(new window.Event('visibilitychange'));
    });
    const rerender = () => view.rerender(element());
    const freeze = (ms: number) => { now += ms; };
    return { ros, view, page, published, joint, send, ticks, rerender, hide, freeze, reason: () => reason, done };
}

test('only a stick pushed with the deadman held moves the arm, from the pose it holds', async (t) => {
    const robot = await arm(t);
    await robot.send(joyOf(1), 5);
    assert.deepEqual(robot.published, []);
    await robot.send(joyOf(0, DEADMAN), 5);
    assert.deepEqual(robot.published, []);
    assert.equal(robot.reason(), DRIVING_REASON);
    await robot.send(joyOf(1, DEADMAN));
    assert.ok(Math.abs(robot.published[0].Elbow - (0.5 + 30 * Math.PI / 180 * 0.05)) < 1e-9);
    await robot.done();
});

test('releasing the deadman stops the arm where it is, once, then nothing is sent', async (t) => {
    const robot = await arm(t);
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 4);
    const sent = robot.published.length;
    const last = robot.published[sent - 1].Elbow;
    robot.joint.actualValue = last - 0.1;
    await robot.send(joyOf(1), 5);
    assert.equal(robot.published.length, sent + 1);
    const stopped = robot.published[sent].Elbow;
    assert.ok(stopped < last && stopped >= last - 0.1, `${stopped} ${last}`);
    assert.equal(robot.joint.currentValue, stopped);
    assert.equal(robot.reason(), undefined);
    await robot.done();
});

test('a silent or unplugged gamepad stops the arm until the deadman is released', async (t) => {
    const robot = await arm(t);
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 2);
    await robot.ticks(5);
    const sent = robot.published.length;
    await robot.send(joyOf(1, DEADMAN), 3);
    assert.equal(robot.published.length, sent);
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN));
    assert.equal(robot.published.length, sent + 1);
    await robot.done();
});

function plug(t: TestContext) {
    const buttons = Array.from({ length: 17 }, () => ({ pressed: false, value: 0 }));
    const pad = { id: 'pad', mapping: 'standard', connected: true, axes: [0, 0, 0, -1], buttons };
    Object.defineProperty(navigator, 'getGamepads', { configurable: true, value: () => [pad] });
    t.after(() => Reflect.deleteProperty(navigator, 'getGamepads'));
    return pad;
}

test('only the chosen gamepad drives, and both stop', async (t) => {
    const robot = await arm(t);
    const { buttons } = plug(t);
    chooseSource('browser');
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 3);
    assert.equal(robot.published.length, 0);
    await robot.send(joyOf(0));
    buttons[4].pressed = true;
    await robot.send(joyOf(0), 3);
    const sent = robot.published.length;
    assert.ok(sent > 0);
    await robot.send(joyOf(0, STOP));
    await robot.send(joyOf(0), 3);
    assert.equal(robot.published.length, sent + 1);
    buttons[4].pressed = false;
    chooseSource('car');
    await robot.send(joyOf(0));
    buttons[4].pressed = true;
    await robot.send(joyOf(0), 3);
    assert.equal(robot.published.length, sent + 1);
    await robot.send(joyOf(1, DEADMAN));
    assert.equal(robot.published.length, sent + 2);
    await robot.done();
});

test('a second gamepad at rest does not stand for the released deadman of the chosen one', async (t) => {
    const robot = await arm(t);
    const pad = plug(t);
    chooseSource('browser');
    await robot.send(joyOf(0));
    pad.buttons[4].pressed = true;
    await robot.send(joyOf(0), 2);
    const moving = robot.published.length;
    assert.ok(moving > 0);
    pad.connected = false;
    await robot.send(joyOf(0), 3);
    const sent = robot.published.length;
    pad.connected = true;
    await robot.send(joyOf(0), 3);
    assert.equal(robot.published.length, sent);
    await robot.done();
});

test('stop holds the arm until the deadman is released', async (t) => {
    const robot = await arm(t);
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 2);
    const moving = robot.published.length;
    await robot.send(joyOf(1, DEADMAN, STOP));
    const sent = robot.published.length;
    assert.equal(sent, moving + 1);
    await robot.send(joyOf(1, DEADMAN), 3);
    assert.equal(robot.published.length, sent);
    await robot.done();
});

test('a deadman already held when control is taken does not move the arm', async (t) => {
    const robot = await arm(t);
    await robot.send(joyOf(1, DEADMAN), 5);
    assert.deepEqual(robot.published, []);
    await robot.done();
});

test('without control nothing is sent, not even a stop', async (t) => {
    const robot = await arm(t);
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 2);
    const sent = robot.published.length;
    robot.page.isSending = false;
    await robot.rerender();
    await robot.send(joyOf(1, DEADMAN), 3);
    assert.equal(robot.published.length, sent);
    await robot.done();
});

type Arm = Awaited<ReturnType<typeof arm>>;

async function withoutTimers(robot: Arm, joy: ReturnType<typeof joyOf> | null, count: number) {
    for (let i = 0; i < count; i += 1) {
        robot.freeze(TICK_MS);
        if (joy) await robot.ros.receiveMessage('/joy', joy);
        await robot.ros.receiveMessage('/joint_states', { name: ['Elbow'], position: [robot.joint.actualValue] });
    }
}

test('the gamepad of the robot keeps moving the arm in a hidden tab, where timers sleep', async (t) => {
    const robot = await arm(t);
    await robot.hide();
    await withoutTimers(robot, joyOf(1, DEADMAN), 2);
    assert.equal(robot.published.length, 0);
    await withoutTimers(robot, joyOf(0), 1);
    await withoutTimers(robot, joyOf(1, DEADMAN), 4);
    assert.equal(robot.published.length, 4);
    await robot.done();
});

const HIDDEN_STOPS: Record<string, { joy: ReturnType<typeof joyOf>; end?: (robot: Arm) => Promise<void>; isReleased?: boolean }> = {
    'the deadman is released': { joy: joyOf(1) },
    'stop is pressed': { joy: joyOf(1, DEADMAN, STOP) },
    'control is released': {
        joy: joyOf(1, DEADMAN),
        isReleased: true,
        end: async (robot) => { robot.page.isSending = false; await robot.rerender(); },
    },
    'the gamepad goes silent for 200 ms': {
        joy: joyOf(1, DEADMAN),
        end: async (robot) => { robot.freeze(4 * TICK_MS); await withoutTimers(robot, null, 1); },
    },
};

for (const [name, { joy, end, isReleased = false }] of Object.entries(HIDDEN_STOPS)) {
    test(`the arm stops in a hidden tab when ${name}`, async (t) => {
        const robot = await arm(t);
        await robot.hide();
        await withoutTimers(robot, joyOf(0), 1);
        await withoutTimers(robot, joyOf(1, DEADMAN), 4);
        assert.equal(robot.published.length, 4);
        await end?.(robot);
        await withoutTimers(robot, joy, 1);
        await withoutTimers(robot, joy, 3);
        assert.equal(robot.published.length, isReleased ? 4 : 5);
        if (!isReleased) {
            const [last, held] = robot.published.slice(-2).map(({ Elbow }) => Elbow);
            assert.ok(Math.abs(held - last) < 1.01 * 30 * Math.PI / 180 * TICK_MS / 1000, `${last} ${held}`);
            assert.equal(robot.joint.currentValue, held);
        }
        await robot.done();
    });
}

test('the gamepad of this computer stops the arm when the tab is hidden', async (t) => {
    const robot = await arm(t);
    const { buttons } = plug(t);
    await robot.ticks(1);
    buttons[4].pressed = true;
    await robot.ticks(3);
    const sent = robot.published.length;
    assert.ok(sent > 0);
    await robot.hide();
    await withoutTimers(robot, null, 4);
    assert.equal(robot.published.length, sent + 1);
    await robot.done();
});

test('taking control again leaves the arm to the gamepad of the robot, until it is silent', async (t) => {
    const robot = await arm(t);
    await robot.send(joyOf(0));
    const { buttons } = plug(t);
    robot.page.isSending = false;
    await robot.rerender();
    await robot.ticks(30);
    robot.page.isSending = true;
    await robot.rerender();
    await robot.ticks(2);
    buttons[4].pressed = true;
    await robot.ticks(10);
    assert.deepEqual(robot.published, []);
    buttons[4].pressed = false;
    await robot.ticks(10);
    buttons[4].pressed = true;
    await robot.ticks(3);
    assert.ok(robot.published.length > 0);
    await robot.done();
});

test('the gamepad waits while another module moves the robot', async (t) => {
    const robot = await arm(t, { drivingReasons: ['The leader arm is moving the robot'] });
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 3);
    assert.deepEqual(robot.published, []);
    await robot.done();
});

test('a mapping saved by another page stops the arm until the deadman is released, a new speed does not', async (t) => {
    const robot = await arm(t);
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 2);
    await robot.ros.receive('/lucy/teleop_gamepad/status', { ...STATUS, speed_scale: 0.5 });
    await robot.send(joyOf(1, DEADMAN), 2);
    assert.equal(robot.published.length, 4);
    const controls = { ...STATUS.controls, elbow: { ...STATUS.controls.elbow, invert: true } };
    await robot.ros.receive('/lucy/teleop_gamepad/status', { ...STATUS, controls });
    const last = robot.published.at(-1)!.Elbow;
    await robot.send(joyOf(1, DEADMAN), 4);
    assert.equal(robot.published.length, 5);
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 2);
    assert.equal(robot.published.length, 7);
    assert.ok(robot.published[6].Elbow < last);
    await robot.done();
});

test('the gamepad window rebinds without moving the arm', async (t) => {
    const robot = await arm(t);
    await act(async () => robot.view.container.querySelector<HTMLButtonElement>('button[data-rail]')!.click());
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 3);
    assert.deepEqual(robot.published, []);
    await robot.done();
});

test('a deadman held while the on-screen gamepad is open does not move the arm when the window closes', async (t) => {
    const robot = await arm(t);
    const rail = () => act(async () => robot.view.container.querySelector<HTMLButtonElement>('button[data-rail]')!.click());
    await rail();
    await act(async () => document.querySelector<HTMLInputElement>('input[type="radio"][value="screen"]')!.click());
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 2);
    await rail();
    await robot.send(joyOf(1, DEADMAN), 3);
    assert.deepEqual(robot.published, []);
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 2);
    assert.equal(robot.published.length, 2);
    await robot.done();
});

test('the speed set in the window is sent to the robot, and the arm moves at the speed it answers', async (t) => {
    const robot = await arm(t);
    await act(async () => robot.view.container.querySelector<HTMLButtonElement>('button[data-rail]')!.click());
    await robot.send(joyOf(0));
    const slider = document.querySelector<HTMLElement>('[role="slider"][aria-label="Speed"]')!;
    assert.deepEqual(['aria-valuenow', 'aria-valuemax'].map((name) => slider.getAttribute(name)), ['30', '30']);
    for (const type of ['keydown', 'keyup']) {
        await act(async () => { slider.dispatchEvent(new window.KeyboardEvent(type, { key: 'ArrowLeft', keyCode: 37, which: 37, bubbles: true })); });
    }
    const [{ parameters }] = robot.ros.serviceCalls('/lucy_teleop_gamepad/set_parameters') as { parameters: { name: string; value: { double_value: number } }[] }[];
    assert.equal(parameters[0].name, 'speed_scale');
    assert.equal(parameters[0].value.double_value * 30, 25);
    await act(async () => document.querySelector<HTMLButtonElement>('.lucy-movable-modal button[aria-label^="Close"]')!.click());
    await robot.ros.receive('/lucy/teleop_gamepad/status', { ...STATUS, speed_scale: 0.5 });
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 2);
    const [before, after] = robot.published.slice(-2);
    assert.equal(Math.round((after.Elbow - before.Elbow) / 0.05 * 180 / Math.PI), 15);
    await robot.done();
});

test('without control the speed is read-only', async (t) => {
    const robot = await arm(t);
    robot.page.isSending = false;
    await robot.rerender();
    await act(async () => robot.view.container.querySelector<HTMLButtonElement>('button[data-rail]')!.click());
    await robot.send(joyOf(0));
    const slider = document.querySelector<HTMLElement>('[role="slider"][aria-label="Speed"]')!;
    assert.equal(slider.getAttribute('aria-disabled'), 'true');
    await robot.done();
});

test('the target follows the joint states of the robot, fresher than those of the page', async (t) => {
    const robot = await arm(t);
    await robot.send(joyOf(0));
    await robot.ros.receiveMessage('/joint_states', { name: ['Elbow'], position: [0.4] });
    await robot.send(joyOf(1, DEADMAN), 20);
    assert.ok(Math.abs(robot.published.at(-1)!.Elbow - (0.4 + 10 * Math.PI / 180)) < 1e-9);
    await robot.done();
});

test('fine is a switch, shown in the window, and off again once the gamepad is lost', async (t) => {
    const robot = await arm(t);
    const fineShown = () => document.querySelector('[data-action="fine"] .ant-tag')?.textContent;
    const step = async () => {
        await robot.send(joyOf(1, DEADMAN), 2);
        const [before, after] = robot.published.slice(-2);
        return Math.round((after.Elbow - before.Elbow) / 0.05 * 180 / Math.PI);
    };
    await robot.send(joyOf(0));
    assert.equal(await step(), 30);
    await robot.send(joyOf(0, DEADMAN, FINE), 3);
    assert.equal(await step(), 3);
    await robot.send(joyOf(0, FINE));
    await robot.send(joyOf(0));
    assert.equal(await step(), 30);
    await robot.send(joyOf(0, FINE));
    await act(async () => robot.view.container.querySelector<HTMLButtonElement>('button[data-rail]')!.click());
    await robot.send(joyOf(0));
    assert.equal(fineShown(), 'RB (on)');
    for (let lost = 0; lost < 2; lost += 1) {
        await robot.ticks(5);
        await robot.send(joyOf(0));
        assert.equal(fineShown(), 'RB');
    }
    await robot.done();
});

async function reaching(t: TestContext, stepMm = 5) {
    t.mock.method(RobotDescriptionHandler.getInstance(), 'subscribe', (listener: (urdf: string) => void) => { listener(ARM_URDF); return () => {}; });
    const robot = await arm(t);
    const at: Record<string, number> = { Base: 0, Shoulder: 0.2, Elbow: 0.2, Wrist: 0 };
    robot.page.joints = Object.entries(at).map(([name, value]) => ({ ...robot.joint, name, currentValue: value, actualValue: value, minValue: -1.7, maxValue: 1.7 }));
    robot.page.publishPose = (pose) => {
        const late = robot.published.at(-1);
        robot.published.push(pose);
        for (const joint of robot.page.joints) joint.actualValue = late?.[joint.name] ?? joint.actualValue;
    };
    const arrive = () => { for (const joint of robot.page.joints) joint.actualValue = robot.published.at(-1)![joint.name] ?? joint.actualValue; };
    robot.page.loadPose = (pose) => { for (const joint of robot.page.joints) joint.currentValue = pose[joint.name] ?? joint.currentValue; };
    await robot.ros.receive('/lucy/teleop_gamepad/status', {
        ...STATUS,
        lowest_mm: 0,
        actions: [
            ...STATUS.actions.slice(0, 3),
            { action: 'side', input: 'axis', label: 'Side', hint: '', along: 'y', mm_per_s: 100 },
            { action: 'tilt', input: 'button', label: 'Tilt', hint: '', joint: 'Wrist', degrees_per_s: 60 },
            { action: 'step', input: 'button', label: 'Step', hint: '', along: 'y', step_mm: stepMm },
            { action: 'forward', input: 'axis', label: 'Forward', hint: '', along: 'x', mm_per_s: 100 },
        ],
        controls: { deadman: DEADMAN, stop: STOP, fine: FINE, side: { axis: 3, invert: false, deadzone: 0.15 }, step: 12, tilt: 1 },
    });
    const side = () => {
        const [base, shoulder, elbow] = robot.page.joints.map((joint) => joint.actualValue!);
        return 100 * Math.sin(base) * (Math.sin(shoulder) + 1.5 * Math.cos(shoulder + elbow));
    };
    savedCamera.target = [0, 0, 0];
    savedCamera.position = [-3, 1, 0];
    return { ...robot, side, arrive };
}

test('a stick moves the gripper, and a D-pad press moves it by one step that stays', async (t) => {
    const { side, arrive, ...robot } = await reaching(t);
    await robot.send(joyOf(0, 12));
    await robot.send(joyOf(0, DEADMAN, 12), 3);
    assert.equal(robot.published.length, 0);
    await robot.send(joyOf(0, DEADMAN));
    await robot.send(joyOf(0, DEADMAN, 12), 5);
    arrive();
    assert.ok(Math.abs(side() - 5) < 0.3, `${side()}`);
    await robot.send(joyOf(0, DEADMAN), 5);
    assert.ok(Math.abs(side() - 5) < 0.3, `${side()}`);
    await robot.send(joyOf(1, DEADMAN), 10);
    assert.ok(side() > 45 && side() < 56, `${side()}`);
    const sent = robot.published.length;
    await robot.send(joyOf(1), 5);
    assert.equal(robot.published.length, sent + 1);
    await robot.done();
});

test('releasing the deadman drops what is left of a step', async (t) => {
    const { side, arrive, ...robot } = await reaching(t, 40);
    await robot.send(joyOf(0));
    await robot.send(joyOf(0, DEADMAN, 12), 2);
    await robot.send(joyOf(0, 12));
    arrive();
    const stopped = side();
    assert.ok(stopped > 5 && stopped < 15, `${stopped}`);
    await robot.send(joyOf(0, DEADMAN, 12), 5);
    arrive();
    assert.ok(Math.abs(side() - stopped) < 0.3, `${side()}`);
    await robot.done();
});

test('a page that freezes for a second moves the gripper by one short step', async (t) => {
    const robot = await reaching(t);
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 4);
    const before = robot.published.at(-1)!;
    robot.freeze(1000);
    await robot.send(joyOf(1, DEADMAN));
    const after = robot.published.at(-1)!;
    assert.ok(after.Base > before.Base && after.Base - before.Base < 9 * Math.PI / 180, `${before.Base} ${after.Base}`);
    await robot.done();
});

test('the stick follows the view from one push to the next, not during a push', async (t) => {
    const { side, ...robot } = await reaching(t);
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 6);
    const first = side();
    assert.ok(first > 10, `${first}`);
    savedCamera.position = [3, 1, 0];
    await robot.send(joyOf(1, DEADMAN), 4);
    const second = side();
    assert.ok(second > first + 10, `${second}`);
    await robot.send(joyOf(0, DEADMAN), 3);
    await robot.send(joyOf(1, DEADMAN), 6);
    assert.ok(side() < second - 10, `${side()}`);
    const third = side();
    savedCamera.position = [-3, 1, 0];
    await robot.send(joyOf(0), 2);
    await robot.send(joyOf(1, DEADMAN), 6);
    assert.ok(side() > third + 10, `${side()}`);
    await robot.done();
});

const withJaw = {
    ...STATUS,
    actions: [
        ...STATUS.actions,
        { action: 'slow', input: 'axis', label: 'Slow', hint: '' },
        { action: 'jaw', input: 'axis', label: 'Jaw', hint: '', joint: 'Jaw', released_at: 'max' },
    ],
    controls: { ...STATUS.controls, slow: { axis: 4, invert: false, deadzone: 0 }, jaw: { axis: 5, invert: false, deadzone: 0 } },
};

async function jawed(t: TestContext) {
    const robot = await arm(t);
    const jaw = { ...robot.joint, name: 'Jaw', currentValue: 0, targetValue: 0, actualValue: 0, minValue: 0, maxValue: 2 };
    robot.page.joints.push(jaw);
    const shown: number[] = [];
    robot.page.loadPose = (pose) => {
        if (pose.Jaw === undefined) return;
        jaw.currentValue = pose.Jaw;
        shown.push(pose.Jaw);
    };
    await robot.ros.receive('/lucy/teleop_gamepad/status', { ...withJaw, speed_scale: 0.1 });
    const squeeze = (pull: number, ...pressed: number[]) => robot.send({ ...joyOf(0, ...pressed), axes: [0, 0, 0, 0, -1, 0 - pull] });
    return { ...robot, jaw, shown, squeeze, sent: () => robot.published.map(({ Jaw }) => Jaw) };
}

test('the jaw and its slider are where the trigger is at the next reading, whatever the speed and the distance', async (t) => {
    const robot = await jawed(t);
    await robot.squeeze(0);
    for (const pull of [0, 1, 0.25, 1, 0]) await robot.squeeze(pull, DEADMAN);
    assert.deepEqual(robot.sent(), [2, 0, 1.5, 0, 2]);
    assert.deepEqual(robot.shown, robot.sent());
    await robot.done();
});

test('the trigger alone holds a joint still on its way to another pose', async (t) => {
    const robot = await jawed(t);
    robot.joint.currentValue = 1;
    robot.joint.actualValue = 0.2;
    await robot.squeeze(0);
    await robot.squeeze(0.5, DEADMAN);
    await robot.squeeze(1, DEADMAN);
    assert.deepEqual(robot.published, [{ Elbow: 0.2, Jaw: 1 }, { Elbow: 0.2, Jaw: 0 }]);
    await robot.done();
});

test('the trigger moves nothing without the deadman, and a release keeps the grip once', async (t) => {
    const robot = await jawed(t);
    await robot.squeeze(1);
    await robot.squeeze(0);
    assert.deepEqual(robot.published, []);
    robot.jaw.currentValue = 2;
    robot.jaw.actualValue = 1;
    for (let i = 0; i < 6; i += 1) await robot.squeeze(1, DEADMAN);
    await robot.squeeze(0);
    await robot.squeeze(0);
    assert.deepEqual(robot.sent(), [0, 0]);
    await robot.done();
});

function macMotor() {
    let level = 0;
    let end = 0;
    const felt = () => (performance.now() < end ? level : 0);
    return {
        felt,
        reset: async () => { end = 0; },
        playEffect: async (_: string, { duration, strongMagnitude }: { duration: number; strongMagnitude: number }) => {
            level = strongMagnitude * (felt() || 1);
            end = performance.now() + duration;
        },
    };
}

async function gripping(t: TestContext) {
    const robot = await jawed(t);
    const motor = macMotor();
    const buttons = Array.from({ length: 17 }, () => ({ pressed: false, value: 0 }));
    const pad = { id: 'pad', mapping: 'standard', connected: true, axes: [0, 0, 0, 0], buttons, vibrationActuator: motor };
    Object.defineProperty(navigator, 'getGamepads', { configurable: true, value: () => [pad] });
    t.after(() => Reflect.deleteProperty(navigator, 'getGamepads'));
    robot.jaw.actualValue = 1;
    buttons[7].value = 0.6;
    await robot.ticks(8);
    assert.equal(motor.felt(), 0);
    buttons[4].pressed = true;
    await robot.ticks(8);
    return { ...robot, motor, buttons };
}

test('the gamepad vibrates on an object, up to full strength with the trigger, for as long as it presses', async (t) => {
    const robot = await gripping(t);
    const soft = robot.motor.felt();
    assert.ok(soft > 0 && soft < 1, `${soft}`);
    robot.buttons[7].value = 1;
    await robot.ticks(8);
    assert.equal(robot.motor.felt(), 1);
    await robot.ticks(150);
    assert.equal(robot.motor.felt(), 1);
    robot.buttons[7].value = 0.6;
    await robot.ticks(8);
    assert.equal(robot.motor.felt(), soft);
    await robot.done();
});

type Gripping = Awaited<ReturnType<typeof gripping>>;

test('the vibration has eight steps that follow the measured load of the jaw', async (t) => {
    const robot = await gripping(t);
    const feltAt = async (load: number) => {
        await robot.ros.receiveMessage('/dynamic_joint_states', { joint_names: ['Jaw'], interface_values: [{ interface_names: ['load'], values: [load] }] });
        await robot.ticks(1);
        return robot.motor.felt();
    };
    assert.equal(await feltAt(0.1), 0);
    const felt: number[] = [];
    for (let load = 0.18; load <= 1; load += 0.02) felt.push(await feltAt(load));
    const steps = [...new Set(felt)];
    assert.deepEqual(steps, [...steps].sort((a, b) => a - b));
    assert.equal(steps.length, 8);
    assert.equal(steps[7], 1);
    steps.slice(1).forEach((step, i) => assert.ok(step / steps[i] > 1.3, `${steps}`));
    const held = await feltAt(0.68);
    for (const load of [0.67, 0.69, 0.68, 0.7]) assert.equal(await feltAt(load), held);
    await robot.done();
});

const ENDS: Record<string, (robot: Gripping) => Promise<void>> = {
    'the deadman is released': async (robot) => { robot.buttons[4].pressed = false; },
    'stop is pressed': async (robot) => { robot.buttons[0].pressed = true; },
    'control is released': async (robot) => { robot.page.isSending = false; await robot.rerender(); },
    'the tab is hidden': (robot) => robot.hide(),
};

for (const [name, end] of Object.entries(ENDS)) {
    test(`the vibration ends when ${name}`, async (t) => {
        const robot = await gripping(t);
        assert.ok(robot.motor.felt() > 0);
        await end(robot);
        await robot.ticks(1);
        assert.equal(robot.motor.felt(), 0);
        await robot.done();
    });
}

test('the vibration ends with the page, closed or left', async (t) => {
    const robot = await gripping(t);
    assert.ok(robot.motor.felt() > 0);
    window.dispatchEvent(new window.Event('pagehide'));
    assert.equal(robot.motor.felt(), 0);
    await robot.ticks(1);
    assert.ok(robot.motor.felt() > 0);
    await robot.done();
    assert.equal(robot.motor.felt(), 0);
});

test('a jaw that presses on nothing leaves the vibration test alone', async (t) => {
    const robot = await gripping(t);
    robot.buttons[4].pressed = false;
    await robot.ticks(2);
    vibrate(0.3);
    await robot.ticks(4);
    assert.equal(robot.motor.felt(), 0.3);
    vibrate(0);
    await robot.done();
});
