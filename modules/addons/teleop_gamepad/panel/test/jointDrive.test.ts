import '@panel-test/withoutMessageChannel.ts';
import { act, render } from '@panel-test/react-harness.ts';
import { test, type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import type { ControlPage } from '@panel/features/panelModules.ts';
import gamepad from '../index.tsx';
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
    const element = () => React.createElement(Page);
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
    return { view, page, published, joint, send, ticks, rerender, hide, reason: () => reason, done };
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

test('a hidden tab stops the arm', async (t) => {
    const robot = await arm(t);
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 2);
    const sent = robot.published.length;
    await robot.hide();
    await robot.send(joyOf(1, DEADMAN), 3);
    assert.equal(robot.published.length, sent + 1);
    await robot.done();
});

test('the gamepad waits while another module moves the robot', async (t) => {
    const robot = await arm(t, { drivingReasons: ['The leader arm is moving the robot'] });
    await robot.send(joyOf(0));
    await robot.send(joyOf(1, DEADMAN), 3);
    assert.deepEqual(robot.published, []);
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
