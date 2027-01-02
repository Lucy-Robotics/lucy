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
import * as THREE from 'three';
import { _roots } from '@react-three/fiber';
import Robot3DViewer from '../src/Pages/Robot3DViewer.tsx';
import { JointControl } from '../src/Components/ControlPage/JointControl.tsx';
import { HIGHLIGHT_COLOR, OVERHEATED_COLOR } from '../src/Constants/theme.ts';
import { MotorOverheatContext } from '../src/contexts/MotorOverheatContext.ts';
import { describeRobot } from './describeRobot.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { ROBOT_URDF } from './fixtures/backendReplies.ts';

await (await renderScene(React.createElement('group'))).unmount();
Object.assign(window, { WebGLRenderingContext: class {} });
const SIZE = { x: 0, y: 0, left: 0, top: 0, right: 800, bottom: 600, width: 800, height: 600 };
window.HTMLElement.prototype.getBoundingClientRect = () => SIZE as DOMRect;

const GHOST_RENDER_ORDER = 10;
const withOverheat = (joints: string[], child: React.ReactElement) => React.createElement(MotorOverheatContext.Provider, {
    value: { temperatures: new Map(joints.map((name) => [name, 62])), trippedJoints: new Set(joints), canContinue: false, continueWithOverheat: () => {} },
}, child);

test('an overheated joint without a position reading is red in the 3D view, and so is a ghost that it holds back', async (t) => {
    const ros = fakeRosConnection();
    const view = await render(withOverheat(['neck_joint'], React.createElement(Robot3DViewer)));
    t.after(async () => {
        await view.unmount();
        await ros.setConnection('disconnected');
    });
    await ros.setConnection('connected');
    await describeRobot(ROBOT_URDF);
    await act(async () => window.dispatchEvent(new window.Event('resize')));
    const coloursOf = (isGhost: boolean) => {
        const colours = new Set<string>();
        _roots.get(view.container.querySelector('canvas')!)?.store.getState().scene.traverse((o) => {
            const mesh = o as THREE.Mesh;
            const { color } = (mesh.material ?? {}) as { color?: THREE.Color };
            if (color && (mesh.renderOrder === GHOST_RENDER_ORDER) === isGhost) colours.add(`#${color.getHexString()}`);
        });
        return [...colours];
    };
    const ghostIs = (colour: string) => waitFor(() => coloursOf(true).join() === colour.toLowerCase());
    const aimAt = (name: string[], position: number[]) => ros.receiveMessage('/lucy/target_pose', { name, position });

    assert.ok(await waitFor(() => coloursOf(false).includes(OVERHEATED_COLOR)), 'the part it moves is red');
    await aimAt(['neck_joint'], [0.5]);
    assert.ok(await ghostIs(OVERHEATED_COLOR));
    await aimAt([], []);
    assert.ok(await ghostIs(OVERHEATED_COLOR), 'it fades out in red');
    await aimAt(['neck_joint', 'other_joint'], [0, 0.5]);
    assert.ok(await ghostIs(HIGHLIGHT_COLOR), 'another joint on its way keeps the accent colour');
});

test('the card of a joint says that it is overheated, with control or not', async () => {
    const joint = { name: 'Elbow', currentValue: 1, targetValue: 1, minValue: 0, maxValue: 2, type: 'revolute' as const, category: 'Arm' };
    const card = (hot: string[], disabled: boolean) => withOverheat(hot, React.createElement(JointControl, { joint, disabled, onValueChange: () => {} }));
    const view = await render(card(['Pitch'], false));
    try {
        const overheated = () => view.container.querySelector<HTMLElement>('.joint-overheated');
        assert.equal(overheated(), null, 'the heat of another joint does not count');
        for (const disabled of [false, true]) {
            await view.rerender(card(['Elbow'], disabled));
            assert.equal(overheated()?.style.getPropertyValue('--color-overheated'), OVERHEATED_COLOR);
        }
        await view.rerender(card([], false));
        assert.equal(overheated(), null);
    } finally {
        await view.unmount();
    }
});
