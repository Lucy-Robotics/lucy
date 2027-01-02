/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { renderScene } from './r3f-harness.ts';
import { test, type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import * as THREE from 'three';
import { _roots } from '@react-three/fiber';
import Robot3DViewer from '../src/Pages/Robot3DViewer.tsx';
import { HIGHLIGHT_COLOR, TEXT_PRIMARY } from '../src/Constants/theme.ts';
import { JointMoveContext, createJointMoveStore } from '../src/hooks/useJointMove.ts';
import { setGhostVisible } from '../src/hooks/useGhostVisible.ts';
import type { MotorOverheat } from '../src/hooks/useMotorOverheatGuard.ts';
import { MotorOverheatContext } from '../src/contexts/MotorOverheatContext.ts';
import { setLiveDrag } from '../src/hooks/useLiveDrag.ts';
import { describeRobot } from './describeRobot.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { ROBOT_URDF } from './fixtures/backendReplies.ts';

await (await renderScene(React.createElement('group'))).unmount();
Object.assign(window, { WebGLRenderingContext: class {} });
const SIZE = { x: 0, y: 0, left: 0, top: 0, right: 800, bottom: 600, width: 800, height: 600 };
window.HTMLElement.prototype.getBoundingClientRect = () => SIZE as DOMRect;

const GHOST_RENDER_ORDER = 10;

async function showGhost(t: TestContext, overheat: MotorOverheat | null = null) {
    fakeRosConnection();
    const store = createJointMoveStore();
    const view = await render(React.createElement(JointMoveContext.Provider, { value: store },
        React.createElement(MotorOverheatContext.Provider, { value: overheat }, React.createElement(Robot3DViewer))));
    t.after(async () => {
        await view.unmount();
        setLiveDrag(false);
        setGhostVisible(true);
    });
    await describeRobot(ROBOT_URDF);
    await act(async () => window.dispatchEvent(new window.Event('resize')));
    const ghostColours = () => {
        const colours = new Set<string>();
        _roots.get(view.container.querySelector('canvas')!)?.store.getState().scene.traverse((o) => {
            const mesh = o as THREE.Mesh;
            if (mesh.isMesh && mesh.renderOrder === GHOST_RENDER_ORDER && mesh.material instanceof THREE.MeshStandardMaterial) {
                colours.add(`#${mesh.material.color.getHexString()}`);
            }
        });
        return [...colours];
    };
    assert.ok(await waitFor(() => ghostColours().length > 0), 'the ghost is in the scene');
    return { store, ghostColours };
}

const AIM = [TEXT_PRIMARY.toLowerCase()];
const SENT = [HIGHLIGHT_COLOR.toLowerCase()];

test('the ghost is white while a joint is held, and takes the accent colour once released', async (t) => {
    const { store, ghostColours } = await showGhost(t);
    await act(async () => store.move('neck_joint', 0.5));
    assert.deepEqual(ghostColours(), AIM);
    await act(async () => store.release());
    assert.deepEqual(ghostColours(), SENT);
});

test('live, the ghost has the accent colour from the first step', async (t) => {
    const { store, ghostColours } = await showGhost(t);
    await act(async () => setLiveDrag(true));
    await act(async () => store.move('neck_joint', 0.5));
    assert.deepEqual(ghostColours(), SENT);
    await act(async () => store.release());
    assert.deepEqual(ghostColours(), SENT);
});

test('a hidden ghost still shows where a release would send the robot, but not a live drag', async (t) => {
    const { store, ghostColours } = await showGhost(t);
    await act(async () => setGhostVisible(false));
    assert.deepEqual(ghostColours(), []);
    await act(async () => store.move('neck_joint', 0.5));
    assert.deepEqual(ghostColours(), AIM);
    await act(async () => store.release());
    assert.deepEqual(ghostColours(), []);
    await act(async () => setLiveDrag(true));
    await act(async () => store.move('neck_joint', 0.5));
    assert.deepEqual(ghostColours(), []);
});

test('live, the ghost of a joint that is off for overheating keeps the colour of the aim', async (t) => {
    const { store, ghostColours } = await showGhost(t, {
        temperatures: new Map(), trippedJoints: new Set(['neck_joint']), canContinue: false, continueWithOverheat: () => {},
    });
    await act(async () => setLiveDrag(true));
    await act(async () => store.move('neck_joint', 0.5));
    assert.deepEqual(ghostColours(), AIM);
});
