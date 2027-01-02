/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './withoutMessageChannel.ts';
import { act, render, renderHook, wait, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { createJointMoveStore } from '../src/hooks/useJointMove.ts';
import { LIVE_STEP_MS, useLiveJointMove } from '../src/hooks/useLiveJointMove.ts';
import { setLiveDrag } from '../src/hooks/useLiveDrag.ts';
import { ControlModeHandler } from '../src/Services/ros/handlers/ControlMode.handler.ts';
import { COMMAND_DURATION_MS } from '../src/Services/ros/handlers/JointState.handler.ts';
import { overheatMock } from '../src/Services/overheatMock.ts';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '../src/contexts/PaginatedCategoriesContext.tsx';
import { RobotControlPanel } from '../src/Pages/RobotControlPanel.tsx';

async function renderLiveMove(isLive = true) {
    const store = createJointMoveStore();
    const sent: [string, number][] = [];
    const send = (name: string, value: number) => { sent.push([name, value]); };
    const hook = await renderHook((live: boolean) => useLiveJointMove(store, live, send), isLive);
    return { store, sent, hook };
}

test('a fast drag sends its first and its latest value, one per step', async () => {
    const { store, sent, hook } = await renderLiveMove();
    for (let value = 1; value <= 20; value++) store.move('Elbow', value);
    assert.deepEqual(sent, [['Elbow', 1]], 'the first move goes at once');
    await wait(LIVE_STEP_MS * 1.5);
    assert.deepEqual(sent, [['Elbow', 1], ['Elbow', 20]], 'then only the latest one');
    await wait(LIVE_STEP_MS * 3);
    store.move('Elbow', 20);
    assert.equal(sent.length, 2, 'a mouse that stands still sends nothing');
    await hook.unmount();
});

test('a drag that is let go or loses its control sends nothing more', async () => {
    const { store, sent, hook } = await renderLiveMove();
    store.move('Elbow', 1);
    store.move('Elbow', 2);
    store.release();
    await wait(LIVE_STEP_MS * 1.5);
    assert.deepEqual(sent, [['Elbow', 1]], 'the release itself is the one that commits');

    store.move('Elbow', 3);
    store.move('Elbow', 4);
    await hook.rerender(false);
    await wait(LIVE_STEP_MS * 1.5);
    await hook.rerender(true);
    store.move('Elbow', 5);
    await wait(LIVE_STEP_MS * 1.5);
    assert.deepEqual(sent.slice(1), [['Elbow', 3]], 'the same drag stays dead once control is back');

    store.release();
    store.move('Elbow', 6);
    assert.deepEqual(sent.slice(2), [['Elbow', 6]], 'the next drag is live');
    await hook.unmount();
});

const actuator = (joint: string, pin: number) => `
  - { id: ${joint}, board: arm, urdf_joint: ${joint}, virtual_pin: ${pin}, physical_pin: ${pin + 1}, servo_type: '300', offset: 3.14159, direction: 1, scale: 1, limit_min: 2.14159, limit_max: 4.14159, default: 3.14159, enabled: true }`;
const ARM_YAML = `
boards:
  arm:
    controller: { name: arm_controller }
actuators:${actuator('Pitch', 0)}${actuator('Elbow', 1)}
`;
const RAIL_PX = 200;

type Trajectory = { joint_names: string[]; points: { positions: number[]; time_from_start: { nanosec: number } }[] };

async function renderPage() {
    const ros = fakeRosConnection({ hardwareYaml: ARM_YAML });
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotControlPanel)))));
    const cards = () => [...page.container.querySelectorAll<HTMLElement>('.joint-control-card')];
    const slider = (joint: string) => {
        const found = cards().find((card) => card.textContent?.includes(joint))!.querySelector<HTMLElement>('.ant-slider')!;
        for (let el = found; el !== page.container; el = el.parentElement!) {
            el.getBoundingClientRect = () => ({ left: 0, top: 0, width: RAIL_PX, height: 12 }) as DOMRect;
        }
        return found;
    };
    const mouse = (type: string, target: EventTarget, x: number) => act(async () => {
        const event = new window.MouseEvent(type, { bubbles: true, clientX: x, clientY: 6, buttons: 1 });
        Object.defineProperties(event, { pageX: { value: x }, pageY: { value: 6 } });
        target.dispatchEvent(event);
    });
    const give = (clientId: string) => ros.receiveMessage('/lucy/active_client', { data: clientId });
    const commands = () => (ros.publishedMessages('/arm_controller/joint_trajectory') as Trajectory[]).map((msg) => ({
        ...Object.fromEntries(msg.joint_names.map((name, i) => [name, Number(msg.points[0].positions[i].toFixed(2))])),
        ms: msg.points[0].time_from_start.nanosec / 1e6,
    }) as Record<string, number>);
    assert.ok(await waitFor(() => cards().length === 2), 'the page shows both joints');
    const armIsAt = (pitch: number, elbow: number) => ros.receiveMessage('/joint_states', { name: ['Pitch', 'Elbow'], position: [pitch, elbow] });
    await armIsAt(0.2, 0);
    await act(() => wait(150));
    await give(ControlModeHandler.getInstance().clientId);
    const close = async () => {
        await page.unmount();
        await ros.setConnection('disconnected');
        overheatMock.clear();
        setLiveDrag(false);
    };
    return { page, slider, mouse, give, armIsAt, commands, close };
}

test('on release, the robot waits for the end of the drag', async () => {
    const { slider, mouse, commands, close } = await renderPage();
    try {
        await mouse('mousedown', slider('Elbow').querySelector('.ant-slider-handle')!, 100);
        await mouse('mousemove', document, 150);
        await act(() => wait(400));
        assert.ok(commands().every((command) => command.Elbow === 0), 'no command carries the dragged value');
        await mouse('mouseup', document, 150);
        assert.ok(await waitFor(() => commands().at(-1)?.Elbow === 0.5), 'letting go sends it');
    } finally {
        await close();
    }
});

test('live, the dragged joint follows, as a release would, and the others keep their target', async () => {
    const { slider, mouse, commands, close } = await renderPage();
    try {
        await act(async () => setLiveDrag(true));
        await mouse('mousedown', slider('Elbow').querySelector('.ant-slider-handle')!, 100);
        await mouse('mousemove', document, 120);
        assert.deepEqual(commands().at(-1), { Pitch: 0.2, Elbow: 0.2, ms: COMMAND_DURATION_MS });
        await mouse('mousemove', document, 500);
        assert.ok(await waitFor(() => commands().at(-1)?.Elbow === 1), 'it stops on the limit of the joint');
        await mouse('mousemove', document, 160);
        await mouse('mouseup', document, 160);
        assert.ok(await waitFor(() => commands().at(-1)?.Elbow === 0.6), 'the last value always goes');
        assert.ok(commands().every((command) => command.Pitch === 0.2 && command.ms === COMMAND_DURATION_MS));
    } finally {
        await close();
    }
});

test('control lost during a drag stops the robot there, even once control is back', async () => {
    const { slider, mouse, give, armIsAt, commands, close } = await renderPage();
    try {
        await act(async () => setLiveDrag(true));
        await mouse('mousedown', slider('Elbow').querySelector('.ant-slider-handle')!, 100);
        await mouse('mousemove', document, 120);
        await armIsAt(0.2, 0.2);
        await act(() => wait(LIVE_STEP_MS * 1.5));
        const before = commands().length;
        await act(async () => {
            void give('someone-else');
            void mouse('mousemove', document, 130);
        });
        await mouse('mousemove', document, 180);
        await act(() => wait(400));
        assert.equal(commands().length, before, 'nothing goes without control');
        await give(ControlModeHandler.getInstance().clientId);
        await mouse('mousemove', document, 190);
        await act(() => wait(400));
        assert.ok(commands().slice(before).every((command) => command.Elbow === 0.2), 'the old drag does not start again');
    } finally {
        await close();
    }
});

test('a joint whose motor is off for overheating does not follow the drag', async () => {
    const { slider, mouse, commands, close } = await renderPage();
    try {
        await act(async () => setLiveDrag(true));
        await act(async () => overheatMock.set('Elbow', 90));
        await act(() => wait(600));
        const before = commands().length;
        await mouse('mousedown', slider('Elbow').querySelector('.ant-slider-handle')!, 100);
        await mouse('mousemove', document, 180);
        await act(() => wait(200));
        assert.ok(commands().slice(before).every((command) => command.Elbow === 0), 'its target stays where it is');
        assert.ok(slider('Elbow').classList.contains('joint-slider-moving'), 'its slider does not wear the colour of a sent goal');
    } finally {
        await close();
    }
});
