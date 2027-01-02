/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { EMPTY_STATUS } from '../src/features/hardwareConfiguration/calibration/calibrationModel.ts';
import { useCalibrationIdentity, useFollowerArm } from '../src/features/hardwareConfiguration/calibration/useFollowerArm.ts';
import { SwitchHoldProvider, useShareSwitchHold } from '../src/contexts/SwitchHoldContext.tsx';
import { FollowerCalibrationBadge } from '../src/features/hardwareConfiguration/calibration/FollowerCalibrationBadge.tsx';

/** The two hooks the page reads: one blocks TAKE CONTROL, the other colours the 3D arm. */
function ArmState() {
    return React.createElement('i', null, `${useCalibrationIdentity()?.state ?? 'no arm'}, ${useFollowerArm().missing ? 'missing' : 'fine'}`);
}

test('what the real arm reported goes away with its connection, and does not come back on the simulated one', async () => {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null,
        React.createElement(FollowerCalibrationBadge, { robotPackage: 'so_arm101_urdf' }), React.createElement(ArmState)));
    await ros.receive('/lucy/calibration/status', { ...EMPTY_STATUS, identity: { state: 'unreachable', message: 'The host firmware is not answering.' } });
    assert.match(page.container.textContent!, /not answering.*unreachable, missing/);

    await ros.setConnection('disconnected');
    await ros.setConnection('connected');
    assert.equal(page.container.textContent, 'no arm, fine');
    await page.unmount();
    await ros.setConnection('disconnected');
});

test('a refused Apply keeps its reason on screen when the identity service fails too', async () => {
    const ros = fakeRosConnection({ services: {
        '/lucy/calibration/command': { success: false, error: 'servos', message: 'wrist_roll did not answer.', status_json: '' },
        '/lucy/hardware_identity': new Error('the calibration node is restarting'),
    } });
    await ros.setConnection('connected');
    const page = await render(React.createElement(MemoryRouter, null,
        React.createElement(FollowerCalibrationBadge, { robotPackage: 'so_arm101_urdf' })));
    await ros.receive('/lucy/calibration/status', { ...EMPTY_STATUS, identity: { state: 'offsets_differ', message: '' } });
    const click = (selector: string) => act(async () => document.querySelector<HTMLElement>(selector)!.click());
    await click('[data-testid="follower-calibration-badge"] button');
    await click('.ant-popconfirm-buttons .ant-btn-primary');

    await waitFor(() => ros.serviceCalls('/lucy/calibration/command').length > 0);
    await act(async () => {});
    assert.match(page.container.textContent!, /Not applied: wrist_roll did not answer\./);
    await page.unmount();
    await ros.setConnection('disconnected');
});

test('the badge of the next robot waits for the end of the switch', async () => {
    const ros = fakeRosConnection();
    await ros.setConnection('connected');
    const Page = ({ isHeld }: { isHeld: boolean }) => {
        useShareSwitchHold(isHeld);
        return React.createElement(FollowerCalibrationBadge, { robotPackage: 'so_arm101_urdf' });
    };
    const pageHeld = (isHeld: boolean) => React.createElement(MemoryRouter, null,
        React.createElement(SwitchHoldProvider, null, React.createElement(Page, { isHeld })));
    const page = await render(pageHeld(true));
    await ros.receive('/lucy/calibration/status', { ...EMPTY_STATUS, identity: { state: 'unreachable', message: '' } });
    assert.equal(page.container.textContent, '', 'while the switch runs');

    await page.rerender(pageHeld(false));
    assert.match(page.container.textContent!, /Follower not connected/);
    await page.unmount();
    await ros.setConnection('disconnected');
});
