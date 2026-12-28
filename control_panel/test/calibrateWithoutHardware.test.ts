import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeLucyd } from './fakeLucyd.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { ROUTES } from '../src/Constants/routes.ts';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { RobotInstancesProvider } from '../src/contexts/RobotInstancesContext.tsx';
import ConfigurationTabs from '../src/features/hardwareConfiguration/ConfigurationTabs.tsx';

async function open(units: readonly string[], state?: { calibrate: string }) {
    const lucyd = fakeLucyd(['emulator', 'hardware']);
    const ros = fakeRosConnection();
    const page = await render(React.createElement(MemoryRouter, { initialEntries: [{ pathname: ROUTES.robotConfiguration, state }] },
        React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotInstancesProvider, null, React.createElement(ConfigurationTabs)))));
    for (const unit of units) await lucyd.setUnit(`${unit}@inmoov_urdf`, 'active');
    await ros.setConnection('connected');
    const teaser = () => page.container.querySelector('[data-testid=calibration-teaser-message]')?.textContent;
    const close = async () => {
        await page.unmount();
        await ros.setConnection('disconnected');
        lucyd.restore();
    };
    return { page, teaser, close };
}

test('Calibrate without real hardware says how to get the wizard, and still leads to the manual page', async () => {
    const { page, teaser, close } = await open(['lucy.emulator'], { calibrate: 'leader' });
    assert.ok(await waitFor(() => /restart the stack on the Hardware backend/.test(teaser() ?? '')));
    const manual = [...page.container.querySelectorAll('button')].find((entry) => /manual configuration/i.test(entry.textContent ?? ''))!;
    await act(async () => manual.click());
    assert.ok(await waitFor(() => !teaser()));
    await close();
});

for (const [name, units, state] of [
    ['opening the page itself without real hardware', ['lucy.emulator'], undefined],
    ['Calibrate on real hardware, before the calibration node answers,', ['lucy.hardware', 'hardware.robot'], { calibrate: 'leader' }],
    ['Calibrate on a real arm started without the lucy target', ['inmoov_urdf.robot', 'hardware.robot'], { calibrate: 'leader' }],
] as const) {
    test(`${name} asks for no other backend`, async () => {
        const { teaser, close } = await open(units, state);
        await act(async () => new Promise((resolve) => setTimeout(resolve, 300)));
        assert.equal(teaser(), undefined);
        await close();
    });
}
