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
import { ControlModeHandler } from '@panel/Services/ros/handlers/ControlMode.handler.ts';
import { storageService } from '../storage.service.ts';

const reset = () => document.querySelector<HTMLButtonElement>('button[aria-label="Reset all joints"]');
const button = (name: string) => [...document.querySelectorAll('button')]
    .find((entry) => entry.textContent?.trim() === name || entry.getAttribute('aria-label') === name);
const sliderValues = () => [...document.querySelectorAll<HTMLInputElement>('.joint-control-card .ant-input-number-input')]
    .map((input) => Number(input.value));

test('Reset all joints is locked without control, then brings every joint back to rest', async () => {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null, React.createElement(PaginatedCategoriesProvider, null,
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotControlPanel)))));
    try {
        await ros.receive('/lucy/stack_status', { robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Running' });
        assert.ok(await waitFor(() => !!reset() && sliderValues().length > 0));
        assert.equal(reset()!.disabled, true);
        const rest = sliderValues();

        await ros.receive('/lucy/active_client', ControlModeHandler.getInstance().clientId);
        assert.ok(await waitFor(() => !reset()!.disabled));
        const neck = { name: 'neck_joint', currentValue: 0.3, targetValue: 0.3, minValue: 0, maxValue: 3, type: 'revolute' };
        const pose = await storageService.savePose('raised', [neck]);
        await storageService.saveAnimation({ name: 'nod', poseIds: [pose.id], loop: false });
        await act(async () => button('Manage poses & animations')!.click());
        assert.ok(await waitFor(() => !!button('PLAY')));
        await act(async () => button('PLAY')!.click());
        assert.ok(await waitFor(() => sliderValues().join() !== rest.join(), 1000));

        await act(async () => reset()!.click());
        assert.ok(await waitFor(() => sliderValues().join() === rest.join(), 1000));
    } finally {
        await page.unmount();
        await ros.setConnection('disconnected');
    }
});
