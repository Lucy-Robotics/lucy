import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { ROUTES } from '../src/Constants/routes.ts';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { RobotInstancesProvider } from '../src/contexts/RobotInstancesContext.tsx';
import ConfigurationTabs from '../src/features/hardwareConfiguration/ConfigurationTabs.tsx';

async function open(state?: { calibrate: string }) {
    const ros = fakeRosConnection();
    const page = await render(React.createElement(MemoryRouter, { initialEntries: [{ pathname: ROUTES.robotConfiguration, state }] },
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotInstancesProvider, null, React.createElement(ConfigurationTabs)))));
    await ros.setConnection('connected');
    const teaser = () => page.container.querySelector('[data-testid=calibration-teaser-message]')?.textContent;
    const close = async () => {
        await page.unmount();
        await ros.setConnection('disconnected');
    };
    return { page, teaser, close };
}

test('Calibrate without real hardware says how to get the wizard, and still leads to the manual page', async () => {
    const { page, teaser, close } = await open({ calibrate: 'leader' });
    assert.match(teaser() ?? '', /restart the stack on the Hardware backend/);
    const manual = [...page.container.querySelectorAll('button')].find((entry) => /manual configuration/i.test(entry.textContent ?? ''))!;
    await act(async () => manual.click());
    assert.ok(await waitFor(() => !teaser()));
    await close();
});

test('opening the page itself without real hardware shows the manual configuration', async () => {
    const { teaser, close } = await open();
    assert.equal(teaser(), undefined);
    await close();
});
