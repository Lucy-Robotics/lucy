/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, render, renderHook, waitFor } from './react-harness.ts';
import { notification } from 'antd';
import assert from 'node:assert/strict';
import { beforeEach, test } from 'node:test';
import React from 'react';
import { MemoryRouter } from 'react-router-dom';
import ROSLIB from 'roslib';
import { describeRobot } from './describeRobot.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { ActiveHardwareRosProvider } from '../src/contexts/ActiveHardwareRosContext.tsx';
import { FollowerCalibrationBadge } from '../src/features/hardwareConfiguration/calibration/FollowerCalibrationBadge.tsx';
import { useBootRouting } from '../src/features/hardwareConfiguration/calibration/useBootRouting.ts';
import { useCalibrationSession } from '../src/features/hardwareConfiguration/calibration/useCalibrationSession.ts';
import { useOffsetTrims } from '../src/features/hardwareConfiguration/offsets/useOffsetTrims.ts';

const PRESET = 'my_arm';
const STATUS_TOPIC = '/lucy/calibration/status';
const YAML = 'actuators:\n  - { id: pan, urdf_joint: pan_joint, offset: 3.0 }\n';
const URDF = '<robot><ros2_control><joint name="pan_joint"><param name="offset">3.0</param></joint></ros2_control></robot>';
const identity = (state: string) => (
    { state, adapter_serial: 'S', matched_config: PRESET, config_active: false, control_allowed: true, message: '' }
);

let connection: ReturnType<typeof fakeRosConnection>;
let applied: unknown[];
let answers: Record<string, unknown>;

beforeEach(() => {
    applied = [];
    answers = {
        '/config/get': { success: true, robot_package: 'r', config_name: PRESET, config_yaml: YAML },
        '/config/save': { success: true },
        '/config/activate': { success: true },
        '/lucy/hardware_identity': identity('match'),
        '/lucy/calibration/command': { success: true, error: '', message: '', status_json: JSON.stringify({ preset: PRESET }) },
    };
    connection = fakeRosConnection({ services: answers });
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
    let trims!: ReturnType<typeof useOffsetTrims>;
    const Probe = () => {
        trims = useOffsetTrims();
        return null;
    };
    const view = await render(React.createElement(ActiveHardwareRosProvider, null, React.createElement(Probe)));
    await connection.setConnection('connected');
    await describeRobot(URDF);
    await waitFor(() => trims.actuators.length === 1);
    await act(async () => trims.setCorrection('pan_joint', 0.01));
    await act(async () => { await trims.apply(); });
    assert.deepEqual(applied, [PRESET]);
    await connection.setConnection('disconnected');
    await view.unmount();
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
    const view = await render(React.createElement(MemoryRouter, null, React.createElement(ActiveHardwareRosProvider, null, React.createElement(Probe))));
    await connection.setConnection('connected');
    await waitFor(() => applied.length > 0);
    assert.deepEqual(applied, [PRESET]);
    await connection.setConnection('disconnected');
    await view.unmount();
});

test('a preset refused without a reason when connecting an arm says so and is not applied', async (t) => {
    const warning = t.mock.method(notification, 'warning', () => {});
    answers['/config/activate'] = { success: false, message: '' };
    const Probe = () => {
        useBootRouting();
        return null;
    };
    const view = await render(React.createElement(MemoryRouter, null, React.createElement(ActiveHardwareRosProvider, null, React.createElement(Probe))));
    await connection.setConnection('connected');
    await waitFor(() => warning.mock.callCount() > 0);
    assert.match(String(warning.mock.calls[0]?.arguments[0].description), /Could not activate the preset\./);
    assert.deepEqual(applied, []);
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
