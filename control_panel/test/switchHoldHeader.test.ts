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
import { RobotInstancesProvider, useRobotInstancesContext } from '../src/contexts/RobotInstancesContext.tsx';
import { SwitchHoldProvider, useShareSwitchHold } from '../src/contexts/SwitchHoldContext.tsx';

// jsdom refuses the Event of Node, which the settings window dispatches.
Object.assign(globalThis, { Event: (window as unknown as { Event: typeof Event }).Event });

let setHeld: (isHeld: boolean) => void;
let isClosed = false;
const Holder = () => {
    const [isHeld, set] = React.useState(false);
    setHeld = set;
    isClosed = useRobotInstancesContext().isClosed;
    useShareSwitchHold(isHeld);
    return null;
};

test('the header keeps the clients count and the stop button while the bridge restarts for a switch', async () => {
    const ros = fakeRosConnection({ services: { '/lucy/get_client_count': { value: 3 } } });
    await ros.setConnection('connected');
    const page = await render(React.createElement(PaginatedCategoriesProvider, null, React.createElement(ActiveHardwareRosProvider, null,
        React.createElement(RobotInstancesProvider, null,
            React.createElement(SwitchHoldProvider, null, React.createElement(AppHeader), React.createElement(Holder))))));
    const count = () => page.container.querySelector('.header-status-box')?.textContent;
    const stop = () => page.container.querySelector<HTMLButtonElement>('[aria-label="Stop Lucy"]')!;
    assert.ok(await waitFor(() => count() === '3'));

    await act(async () => setHeld(true));
    await ros.setConnection('disconnected');
    assert.equal(count(), '3');
    assert.equal(stop().disabled, false);
    await act(async () => stop().click());
    assert.equal(isClosed, false, 'there is nothing to stop yet');

    await act(async () => setHeld(false));
    assert.equal(count(), '–');
    assert.equal(stop().disabled, true);
    await page.unmount();
});
