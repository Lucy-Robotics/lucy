/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './withoutMessageChannel.ts';
import { render } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { EMPTY_STATUS } from '../src/features/hardwareConfiguration/calibration/calibrationModel.ts';
import { useCalibrationIdentity, useFollowerArm } from '../src/features/hardwareConfiguration/calibration/useFollowerArm.ts';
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
