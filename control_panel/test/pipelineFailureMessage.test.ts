/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { after, test } from 'node:test';
import assert from 'node:assert/strict';
import { act, render, renderHook, waitFor } from './react-harness.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';

const React = await import('react');
const { MemoryRouter } = await import('react-router-dom');
const { applyOffsetTrims } = await import('../src/features/hardwareConfiguration/offsets/applyOffsetTrims.ts');
const { useCalibrationSession } = await import('../src/features/hardwareConfiguration/calibration/useCalibrationSession.ts');
const { FollowerCalibrationBadge } = await import('../src/features/hardwareConfiguration/calibration/FollowerCalibrationBadge.tsx');

const RELOAD_FAILED = 'flash done for board_a, but the reload failed: no answer';
const EXPECTED = new RegExp(`${RELOAD_FAILED}[^]*Confirmed flashed: board_a`);
const identity = { state: 'offsets_differ', adapter_serial: '', matched_config: '', config_active: false, control_allowed: false, message: '' };

const ros = fakeRosConnection({
    hardwareYaml: 'actuators:\n  - { id: pan, urdf_joint: pan_joint, offset: 3, default: 3, limit_min: 2, limit_max: 4 }\n',
    services: {
        '/config/save': { success: true, message: '', validation_errors: [] },
        '/config/activate': { success: true, message: '' },
        '/lucy/hardware_identity': identity,
        '/lucy/calibration/command': { success: true, error: '', message: '', status_json: '{"preset":"calibrated"}' },
    },
});

const connection = ros.bridge.rosConnection as unknown as {
    socket: { onmessage: ((event: { data: string }) => void) | null };
    callOnConnection: (message: { op: string; id: string }) => void;
};
connection.socket = { onmessage: null };
const answerServices = connection.callOnConnection;
connection.callOnConnection = (message) => {
    answerServices(message);
    if (message.op !== 'send_action_goal') return;
    const values = { success: false, message: RELOAD_FAILED, boards_flashed: ['board_a'], errors: ['{"message":"no answer"}'] };
    queueMicrotask(() => connection.socket.onmessage?.({
        data: JSON.stringify({ op: 'action_result', id: message.id, result: true, values }),
    }));
};
await ros.setConnection('connected');

after(() => { setImmediate(() => process.exit()); });

test('applying offset trims tells which boards were flashed before the failure', async () => {
    const request = { corrections: { pan_joint: 0.01 }, robotPackage: 'r', onProgress: () => {} };
    await assert.rejects(applyOffsetTrims(request), EXPECTED);
});

test('activating a calibration tells which boards were flashed before the failure', async () => {
    const session = await renderHook(() => useCalibrationSession('r'), undefined);
    await act(async () => { await session.result.current.activate(); });
    assert.match(session.result.current.error?.message ?? '', EXPECTED);
    await session.unmount();
});

test('applying the calibration of the robot tells which boards were flashed before the failure', async () => {
    const view = await render(React.createElement(MemoryRouter, null, React.createElement(FollowerCalibrationBadge, { robotPackage: 'r' })));
    await ros.receive('/lucy/calibration/status', { phase: 'idle', identity });
    const button = (selector: string) => document.querySelector<HTMLButtonElement>(selector);
    const failure = () => view.container.querySelector('[data-testid="follower-calibration-failure"]');
    await act(async () => button('[data-testid="follower-calibration-badge"] button')!.click());
    assert.ok(await waitFor(() => button('.ant-popconfirm .ant-btn-primary') !== null));
    await act(async () => button('.ant-popconfirm .ant-btn-primary')!.click());
    assert.ok(await waitFor(() => failure() !== null));
    assert.match(failure()!.textContent ?? '', EXPECTED);
    await view.unmount();
});
