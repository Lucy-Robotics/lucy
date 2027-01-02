/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { renderScene } from './r3f-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import type * as THREE from 'three';
import { _roots } from '@react-three/fiber';
import Robot3DViewer from '../src/Pages/Robot3DViewer.tsx';
import { describeRobot } from './describeRobot.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { ROBOT_URDF } from './fixtures/backendReplies.ts';

await (await renderScene(React.createElement('group'))).unmount();
Object.assign(window, { WebGLRenderingContext: class {} });
const SIZE = { x: 0, y: 0, left: 0, top: 0, right: 800, bottom: 600, width: 800, height: 600 };
window.HTMLElement.prototype.getBoundingClientRect = () => SIZE as DOMRect;

test('the robot and its ghost stay in the scene when MOVE changes', async (t) => {
    fakeRosConnection();
    const view = await render(React.createElement(Robot3DViewer));
    t.after(view.unmount);
    await describeRobot(ROBOT_URDF);
    await act(async () => window.dispatchEvent(new window.Event('resize')));
    const robotGroups = () => {
        const groups: (THREE.Object3D | null)[] = [];
        _roots.get(view.container.querySelector('canvas')!)?.store.getState().scene.traverse((o) => {
            if ('isURDFRobot' in o) groups.push(o.parent);
        });
        return groups;
    };
    assert.ok(await waitFor(() => robotGroups().length === 2), 'the robot and its ghost are in the scene');
    const before = robotGroups();
    await act(async () => view.container.querySelector<HTMLElement>('[aria-label="View settings"]')!.click());
    const choose = (name: string) => act(async () => [...document.querySelectorAll('button')].find(({ textContent }) => textContent === name)!.click());
    for (const mode of ['GIZMO', 'GRAB']) {
        await choose(mode);
        const after = robotGroups();
        assert.ok(after.length === 2 && after.every((group, i) => group === before[i]), `${mode} mounted the robot again`);
    }
});
