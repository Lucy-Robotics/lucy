import '@panel-test/withoutMessageChannel.ts';
import { act, render, waitFor } from '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { RobotControlPanel } from '@panel/Pages/RobotControlPanel.tsx';
import { ActiveHardwareRosProvider } from '@panel/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '@panel/contexts/PaginatedCategoriesContext.tsx';

test('the POSES button opens its window, is lit while it is open, and closes it', async () => {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotControlPanel)))));
    try {
        await ros.receive('/lucy/stack_status', { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Running' });
        const button = () => document.querySelector<HTMLButtonElement>('button[aria-label="Manage poses & animations"]')!;
        const isOpen = () => !!document.querySelector('input[placeholder="Pose name"]');
        await waitFor(() => !!button());
        assert.equal(button().getAttribute('aria-pressed'), 'false');

        await act(async () => button().click());
        await waitFor(isOpen);
        assert.equal(button().getAttribute('aria-pressed'), 'true');

        await act(async () => button().click());
        await waitFor(() => !isOpen());
        assert.equal(button().getAttribute('aria-pressed'), 'false');
    } finally {
        await page.unmount();
        await ros.setConnection('disconnected');
    }
});
