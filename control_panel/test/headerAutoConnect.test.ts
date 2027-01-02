/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { AppHeader } from '../src/Components/AppHeader.tsx';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '../src/contexts/PaginatedCategoriesContext.tsx';
import { RobotInstancesProvider } from '../src/contexts/RobotInstancesContext.tsx';

// jsdom refuses the Event of Node, which the settings window dispatches.
Object.assign(globalThis, { Event: (window as unknown as { Event: typeof Event }).Event });

test('the header waits for lucyd before dialling the default bridge', async () => {
    const sockets: { onclose: (() => void) | null }[] = [];
    const globals = globalThis as unknown as { WebSocket: unknown };
    const previous = globals.WebSocket;
    globals.WebSocket = class {
        readyState = 1;
        onclose: (() => void) | null = null;
        constructor() { sockets.push(this); }
        send() {}
        close() {}
    };
    const ros = fakeRosConnection();
    const dialled: string[] = [];
    ros.bridge.connect = (async (url: string) => { dialled.push(url); }) as typeof ros.bridge.connect;
    await ros.setConnection('disconnected');
    const page = await render(React.createElement(PaginatedCategoriesProvider, null, React.createElement(ActiveHardwareRosProvider, null,
        React.createElement(RobotInstancesProvider, null, React.createElement(AppHeader)))));
    assert.equal(page.container.querySelector('.header-status-box')?.textContent, '–', 'the box keeps its place while nothing is connected');
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 1100)); });
    assert.deepEqual(dialled, [], 'lucyd may still name the bridge of a running robot');

    await act(async () => sockets.forEach((socket) => socket.onclose?.()));
    assert.ok(await waitFor(() => dialled.length > 0), 'without lucyd, the default bridge is used');

    await page.unmount();
    globals.WebSocket = previous;
});
