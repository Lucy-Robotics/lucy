import '@panel-test/withoutMessageChannel.ts';
import { act, render, waitFor } from '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeLucyd } from '@panel-test/fakeLucyd.ts';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { RobotControlPanel } from '@panel/Pages/RobotControlPanel.tsx';
import { ActiveHardwareRosProvider } from '@panel/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '@panel/contexts/PaginatedCategoriesContext.tsx';
import { RobotInstancesProvider } from '@panel/contexts/RobotInstancesContext.tsx';

test('the button of an addon installed since the last visit carries a dot until it is clicked', async () => {
    localStorage.setItem('lucy_seen_modules', JSON.stringify(['lucy']));
    const ros = fakeRosConnection();
    await ros.setConnection('disconnected');
    const lucyd = fakeLucyd(['emulator']);
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotInstancesProvider, null, React.createElement(RobotControlPanel))))));
    const button = () => page.container.querySelector<HTMLButtonElement>('.rail-btn[aria-label^="Manage poses"]')!;
    const hasDot = () => button().parentElement!.querySelector('.new-dot') !== null;
    const wasNew = await waitFor(() => !!button() && hasDot());
    const label = button().getAttribute('aria-label')!;
    await act(async () => button().click());
    const isStillNew = hasDot();
    await page.unmount();
    lucyd.restore();
    localStorage.removeItem('lucy_seen_modules');
    assert.ok(wasNew);
    assert.match(label, /, new$/);
    assert.equal(isStillNew, false);
});
