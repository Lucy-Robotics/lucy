/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import '@panel-test/withoutMessageChannel.ts';
import { act, render, waitFor } from '@panel-test/react-harness.ts';
import { renderScene } from '@panel-test/r3f-harness.ts';
import { test, type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import * as THREE from 'three';
import { _roots } from '@react-three/fiber';
import { describeRobot } from '@panel-test/describeRobot.ts';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { ROBOT_URDF } from '@panel-test/fixtures/backendReplies.ts';
import { RobotControlPanel } from '@panel/Pages/RobotControlPanel.tsx';
import { ActiveHardwareRosProvider } from '@panel/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '@panel/contexts/PaginatedCategoriesContext.tsx';
import { ControlModeHandler } from '@panel/Services/ros/handlers/ControlMode.handler.ts';
import { JointStateHandler } from '@panel/Services/ros/handlers/JointState.handler.ts';

await (await renderScene(React.createElement('group'))).unmount();
Object.assign(window, { WebGLRenderingContext: class {} });
Object.assign(globalThis, { AbortController: window.AbortController });
const SIZE = { x: 0, y: 0, left: 0, top: 0, right: 800, bottom: 600, width: 800, height: 600 };
window.HTMLElement.prototype.getBoundingClientRect = () => SIZE as DOMRect;
Object.assign(window.HTMLCanvasElement.prototype, { setPointerCapture: () => {} });

const LEADER = { available: true, enabled: true, device: '/dev/x', calibrated: true, problem: false, message: 'reading' };

type Pressable = THREE.Object3D & { __r3f?: { handlers?: { onPointerDown?: (event: unknown) => void } } };

async function openPage(t: TestContext) {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotControlPanel)))));
    t.after(async () => {
        await page.unmount();
        await ros.setConnection('disconnected');
    });
    await ros.receive('/lucy/stack_status', { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Running' });
    await ros.receive('/lucy/active_client', ControlModeHandler.getInstance().clientId);
    await describeRobot(ROBOT_URDF);
    await act(async () => window.dispatchEvent(new window.Event('resize')));
    const head = () => {
        let mesh: Pressable | null = null;
        _roots.get(page.container.querySelector('canvas')!)?.store.getState().scene.traverse((o) => {
            if (o.parent?.parent?.name === 'head' && 'isMesh' in o) mesh = o;
        });
        return mesh as Pressable | null;
    };
    assert.ok(await waitFor(() => head() !== null), 'the head is in the scene');
    const sent: unknown[] = [];
    t.mock.method(JointStateHandler.getInstance(), 'publishJointStates', (joints: unknown) => sent.push(joints));
    const fire = (type: string, x: number, y: number) => act(async () => window.dispatchEvent(Object.assign(
        new window.Event(type), { pointerId: 1, isPrimary: true, clientX: x, clientY: y })));
    const press = () => act(async () => {
        let target: Pressable | null = head();
        while (target && !target.__r3f?.handlers?.onPointerDown) target = target.parent;
        const mesh = head()!;
        target!.__r3f!.handlers!.onPointerDown!({
            pointerId: 1, isPrimary: true, button: 0, clientX: 400, clientY: 300, object: mesh, eventObject: target,
            intersections: [{ object: mesh }], point: mesh.getWorldPosition(new THREE.Vector3()).add(new THREE.Vector3(0.1, 0, 0)),
            ray: new THREE.Ray(new THREE.Vector3(0, 0, 5), new THREE.Vector3(0, 0, -1)), stopPropagation: () => {},
        });
    });
    return { ros, sent, press, move: () => fire('pointermove', 460, 240), release: () => fire('pointerup', 460, 240) };
}

test('a part of the robot is not dragged while the leader arm drives', async (t) => {
    const { ros, sent, press, move, release } = await openPage(t);
    const drag = async () => {
        sent.length = 0;
        await press();
        await move();
        await release();
        return sent.length;
    };
    assert.equal(await drag(), 1, 'the panel in control drags a part');

    await ros.receive('/lucy/teleop_leader/status', { ...LEADER, reading: true });
    assert.equal(await drag(), 0, 'not while the leader arm drives');

    await ros.receive('/lucy/teleop_leader/status', { ...LEADER, reading: false });
    await press();
    await move();
    await ros.receive('/lucy/teleop_leader/status', { ...LEADER, reading: true });
    sent.length = 0;
    await release();
    assert.deepEqual(sent, [], 'a drag in progress is dropped when it starts to drive');
});
