import '@panel-test/withoutMessageChannel.ts';
import { render, waitFor } from '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from '@panel-test/fakeRosConnection.ts';
import { RobotControlPanel } from '@panel/Pages/RobotControlPanel.tsx';
import { ActiveHardwareRosProvider } from '@panel/contexts/ActiveHardwareRosContext.tsx';
import { PaginatedCategoriesProvider } from '@panel/contexts/PaginatedCategoriesContext.tsx';

test('the control page finds the teleop feature: HANDS is in the windows group', async () => {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotControlPanel)))));
    await ros.receive('/lucy/stack_status', { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Running' });
    const hands = () => page.container.querySelector<HTMLButtonElement>('button[aria-label^="Hands: the robot follows your hand"]');
    assert.ok(await waitFor(() => !!hands()));
    assert.match(hands()!.closest('[role="group"]')!.getAttribute('aria-label')!, /hands/i);
    assert.equal(hands()!.getAttribute('aria-pressed'), 'false');
    await page.unmount();
    await ros.setConnection('disconnected');
});
