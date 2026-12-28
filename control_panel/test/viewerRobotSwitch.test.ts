/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import Robot3DViewer from '../src/Pages/Robot3DViewer.tsx';
import { describeRobot } from './describeRobot.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { ROBOT_URDF } from './fixtures/backendReplies.ts';

// jsdom has no WebGL, and three-stdlib asks once whether a context exists: answer before the first test.
Object.assign(window, { WebGLRenderingContext: class {} });
Object.assign(window.HTMLCanvasElement.prototype, { getContext: () => ({ getExtension: () => null }) });
const phoneMatchMedia = window.matchMedia;
window.matchMedia = ((query: string) => ({ ...phoneMatchMedia(query), matches: /min-width/.test(query) })) as typeof window.matchMedia;

const SAME_ROBOT = ROBOT_URDF.replace('effort="1"', 'effort="2"');
const OTHER_ROBOT = ROBOT_URDF.replace('<robot name="', '<robot name="other_').replaceAll('"head"', '"neck_link"');

for (const [name, nextUrdf, isKept] of [
    ['is kept when the same robot comes back on another backend', SAME_ROBOT, true],
    ['is dropped for another robot', OTHER_ROBOT, false],
] as const) {
    test(`the part followed ${name}`, async (t) => {
        fakeRosConnection();
        const view = await render(React.createElement(Robot3DViewer));
        t.after(view.unmount);
        await describeRobot(ROBOT_URDF);
        const partSelect = () => [...view.container.querySelectorAll('select')].find((select) => select.querySelector('option[value="base_link"]'))!;
        assert.ok(await waitFor(() => !!partSelect()?.querySelector('option[value="head"]')));
        await act(async () => {
            partSelect().value = 'head';
            partSelect().dispatchEvent(new window.Event('change', { bubbles: true }));
        });
        assert.match(view.container.textContent!, /FOLLOWING:head/);

        await view.rerender(React.createElement(Robot3DViewer, { isHeld: true }));
        await describeRobot(null);
        await describeRobot(nextUrdf);
        await view.rerender(React.createElement(Robot3DViewer, { isHeld: false }));
        assert.ok(await waitFor(() => !!partSelect()?.querySelector(isKept ? 'option[value="head"]' : 'option[value="neck_link"]')));
        assert.equal(/FOLLOWING:/.test(view.container.textContent!), isKept);
    });
}
