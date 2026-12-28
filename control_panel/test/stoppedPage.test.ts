/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { fakeLucyd } from './fakeLucyd.ts';
import App from '../src/App.tsx';
import { ThemeProvider } from '../src/contexts/ThemeContext.tsx';

// jsdom refuses the Event of Node, which the settings window dispatches.
Object.assign(globalThis, { Event: (window as unknown as { Event: typeof Event }).Event });
// jsdom has no WebGL, and three-stdlib asks once whether a context exists: answer before the first test.
Object.assign(window, { WebGLRenderingContext: class {} });
Object.assign(window.HTMLCanvasElement.prototype, { getContext: () => ({ getExtension: () => null }) });
localStorage.setItem('gettingStartedCompleted', 'true');

async function renderApp(path: string) {
    const dialled: string[] = [];
    const ros = fakeRosConnection();
    ros.bridge.connect = (async (url: string) => { dialled.push(url); }) as typeof ros.bridge.connect;
    ros.bridge.disconnect = () => undefined;
    await ros.setConnection('connected');
    window.history.pushState(null, '', path);
    const page = await render(React.createElement(ThemeProvider, null, React.createElement(App)));
    return {
        ros,
        dialled,
        isStopped: () => /LUCY IS STOPPED.*Run lucy in a terminal/.test(page.container.textContent!),
        find: (selector: string) => page.container.querySelector<HTMLElement>(selector),
        close: async () => {
            await page.unmount();
            await ros.setConnection('disconnected');
        },
    };
}

type Rig = Awaited<ReturnType<typeof renderApp>>;

const pressStop = async ({ find }: Rig) => {
    const button = () => find('button[aria-label="Stop Lucy"]') as HTMLButtonElement | null;
    assert.ok(await waitFor(() => button()?.disabled === false));
    await act(async () => button()!.click());
};

test('the page stays while its robot is connected, even once lucyd closes', async () => {
    const lucyd = fakeLucyd(['emulator']);
    const rig = await renderApp('/');
    assert.ok(await waitFor(() => !!rig.find('[aria-label="Control Robot"]')));
    lucyd.restore(); // lucyd does not come back
    await lucyd.shutDown();
    assert.equal(rig.isStopped(), false);
    assert.ok(rig.find('[aria-label="Control Robot"]'), 'control can still be released');

    await rig.ros.setConnection('disconnected');
    assert.ok(rig.isStopped());
    await rig.close();
});

test('Stop Lucy shows the stopped page from any page, until Lucy runs again', async () => {
    const globals = globalThis as unknown as { WebSocket: unknown };
    const previous = globals.WebSocket;
    globals.WebSocket = class {
        onclose: (() => void) | null = null;
        constructor(url: string) { if (url.endsWith('/lucyd')) queueMicrotask(() => this.onclose?.()); }
        send() {}
        close() {}
    };
    const rig = await renderApp('/does-not-exist');
    await pressStop(rig);
    assert.equal(rig.isStopped(), false, 'Lucy is still stopping');
    await rig.ros.setConnection('disconnected');
    assert.ok(rig.isStopped());

    rig.dialled.length = 0;
    assert.ok(await waitFor(() => rig.dialled.length > 0), 'the panel keeps looking for Lucy');
    await rig.ros.setConnection('connected');
    assert.equal(rig.isStopped(), false);
    await rig.ros.setConnection('disconnected');
    assert.equal(rig.isStopped(), false, 'a later drop is not a stop');
    await rig.close();
    globals.WebSocket = previous;
});

test('Stop Lucy with a lucyd that stays up brings the robot menu back', async () => {
    const lucyd = fakeLucyd(['emulator']);
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'active');
    const rig = await renderApp('/');
    assert.ok(await waitFor(() => rig.find('[aria-label^="Robot: "]')?.textContent === 'InMoov'));
    await pressStop(rig);
    await rig.ros.setConnection('disconnected');
    await lucyd.setUnit('lucy.emulator@inmoov_urdf', 'inactive');
    assert.ok(await waitFor(() => rig.find('[aria-label^="Robot: "]')?.textContent === 'Choose a robot'));
    assert.equal(rig.isStopped(), false);
    await rig.close();
    lucyd.restore();
});
