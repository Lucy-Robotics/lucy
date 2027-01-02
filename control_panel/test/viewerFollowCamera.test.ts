/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './withoutMessageChannel.ts';
import { act, render, wait, waitFor } from './react-harness.ts';
import { renderScene } from './r3f-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { _roots } from '@react-three/fiber';
import type { OrbitControls } from 'three-stdlib';
import Robot3DViewer from '../src/Pages/Robot3DViewer.tsx';
import { describeRobot } from './describeRobot.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { ROBOT_URDF } from './fixtures/backendReplies.ts';

// The canvas needs a size to draw its scene, and the WebGL context the scene renderer installs.
await (await renderScene(React.createElement('group'))).unmount();
Object.assign(window, { WebGLRenderingContext: class {} });
const SIZE = { x: 0, y: 0, left: 0, top: 0, right: 800, bottom: 600, width: 800, height: 600 };
window.HTMLElement.prototype.getBoundingClientRect = () => SIZE as DOMRect;

/** Longer than the move that frames a part. */
const FRAMING_MS = 800;

test('the zoom on the part followed is kept when the same robot comes back on another backend', async (t) => {
    fakeRosConnection();
    const view = await render(React.createElement(Robot3DViewer));
    t.after(view.unmount);
    await describeRobot(ROBOT_URDF);
    await act(async () => window.dispatchEvent(new window.Event('resize')));
    await act(async () => view.container.querySelector<HTMLElement>('[aria-label="View settings"]')!.click());
    const partSelect = () => [...document.querySelectorAll('select')].find((select) => select.querySelector('option[value="base_link"]'))!;
    assert.ok(await waitFor(() => !!partSelect()?.querySelector('option[value="head"]')));
    const scene = () => _roots.get(view.container.querySelector('canvas')!)!.store.getState();
    const controls = () => scene().controls as unknown as OrbitControls;
    const distance = () => scene().camera.position.distanceTo(controls().target);
    const follow = (part: string) => act(async () => {
        partSelect().value = part;
        partSelect().dispatchEvent(new window.Event('change', { bubbles: true }));
        await wait(FRAMING_MS);
    });
    await follow('head');
    const framed = distance();
    await act(async () => {
        const { camera, invalidate } = scene();
        camera.position.sub(controls().target).multiplyScalar(2).add(controls().target);
        controls().update();
        invalidate();
        await wait(50);
    });
    assert.ok(Math.abs(distance() - 2 * framed) < 1e-3, `zoomed out from ${framed} to ${distance()}`);
    const zoomed = scene().camera.position.clone();

    await view.rerender(React.createElement(Robot3DViewer, { isHeld: true }));
    await describeRobot(null);
    await describeRobot(ROBOT_URDF.replace('effort="1"', 'effort="2"'));
    await view.rerender(React.createElement(Robot3DViewer, { isHeld: false }));
    await act(() => wait(FRAMING_MS));
    assert.match(view.container.textContent!, /FOLLOWING:head/);
    assert.ok(scene().camera.position.distanceTo(zoomed) < 1e-3, `the camera went from ${zoomed.toArray()} to ${scene().camera.position.toArray()}`);

    await follow('');
    await follow('head');
    assert.ok(Math.abs(distance() - framed) < 1e-3, 'picking the part again frames it');
});
