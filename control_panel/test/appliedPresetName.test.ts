/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, render, renderHook, waitFor } from './react-harness.ts';
import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import ROSLIB from 'roslib';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { FollowerCalibrationBadge } from '../src/features/hardwareConfiguration/calibration/FollowerCalibrationBadge.tsx';
import { useBootRouting } from '../src/features/hardwareConfiguration/calibration/useBootRouting.ts';
import { useCalibrationSession } from '../src/features/hardwareConfiguration/calibration/useCalibrationSession.ts';
import { applyOffsetTrims } from '../src/features/hardwareConfiguration/offsets/applyOffsetTrims.ts';

const PRESET = 'my_arm';
const STATUS_TOPIC = '/lucy/calibration/status';
const YAML = 'actuators:\n  - { id: pan, urdf_joint: pan_joint, offset: 3.0 }\n';
const identity = (state: string) => (
    { state, adapter_serial: 'S', matched_config: PRESET, config_active: false, control_allowed: true, message: '' }
);

let connection: ReturnType<typeof fakeRosConnection>;
let applied: unknown[];

beforeEach(() => {
    applied = [];
    connection = fakeRosConnection({
        services: {
            '/config/get': { success: true, robot_package: 'r', config_name: PRESET, config_yaml: YAML },
            '/config/save': { success: true },
            '/config/activate': { success: true },
            '/lucy/hardware_identity': identity('match'),
            '/lucy/calibration/command': { success: true, error: '', message: '', status_json: JSON.stringify({ preset: PRESET }) },
        },
    });
    const ros = connection.bridge.rosConnection as ROSLIB.Ros;
    const socket = { onmessage: null as ((event: { data: string }) => void) | null };
    const callService = ros.callOnConnection;
    Object.assign(ros, { socket });
    ros.callOnConnection = (call: { op: string; id: string; args: { mapping_file: string } }) => {
        if (call.op !== 'send_action_goal') return callService(call);
        applied.push(call.args.mapping_file);
        const reply = { op: 'action_result', id: call.id, result: true, values: { success: true } };
        queueMicrotask(() => socket.onmessage?.({ data: JSON.stringify(reply) }));
    };
});

test('trimmed offsets are applied under the name of the preset they were saved in', async () => {
    await applyOffsetTrims({ corrections: { pan_joint: 0.01 }, robotPackage: 'r', onProgress: () => {} });
    assert.deepEqual(applied, [PRESET]);
});

test('the calibration wizard applies the preset it activated', async () => {
    const session = await renderHook(() => useCalibrationSession('r'), undefined);
    await connection.setConnection('connected');
    await connection.receive(STATUS_TOPIC, { preset: PRESET });
    await act(async () => { await session.result.current.activate(); });
    assert.deepEqual(applied, [PRESET]);
    await connection.setConnection('disconnected');
    await session.unmount();
});

test('connecting a known arm applies the preset bound to it', async () => {
    const Probe = () => {
        useBootRouting();
        return null;
    };
    const view = await render(React.createElement(MemoryRouter, null, React.createElement(Probe)));
    await connection.setConnection('connected');
    await waitFor(() => applied.length > 0);
    assert.deepEqual(applied, [PRESET]);
    await connection.setConnection('disconnected');
    await view.unmount();
});

test('the calibration read from the arm is applied under its preset name', async () => {
    const badge = React.createElement(FollowerCalibrationBadge, { robotPackage: 'r' });
    const view = await render(React.createElement(MemoryRouter, null, badge));
    await connection.setConnection('connected');
    await connection.receive(STATUS_TOPIC, { phase: 'idle', identity: identity('offsets_differ') });
    const click = (selector: string) => act(async () => document.querySelector<HTMLElement>(selector)!.click());
    await click('[data-testid="follower-calibration-badge"] button');
    await click('.ant-popconfirm-buttons .ant-btn-primary');
    await waitFor(() => applied.length > 0);
    assert.deepEqual(applied, [PRESET]);
    await connection.setConnection('disconnected');
    await view.unmount();
});
