/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { after, mock, test } from 'node:test';
import assert from 'node:assert/strict';
import { act, render, renderHook, waitFor } from './react-harness.ts';
import { describeRobot } from './describeRobot.ts';
import { fakePipeline } from './fakePipeline.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';

const React = await import('react');
const { notification } = await import('antd');
const { MemoryRouter } = await import('react-router-dom');
const { ActiveHardwareRosProvider } = await import('../src/contexts/ActiveHardwareRosContext.tsx');
const { useOffsetTrims } = await import('../src/features/hardwareConfiguration/offsets/useOffsetTrims.ts');
const { useBootRouting } = await import('../src/features/hardwareConfiguration/calibration/useBootRouting.ts');
const { useCalibrationSession } = await import('../src/features/hardwareConfiguration/calibration/useCalibrationSession.ts');
const { FollowerCalibrationBadge } = await import('../src/features/hardwareConfiguration/calibration/FollowerCalibrationBadge.tsx');

const RELOAD_FAILED = 'flash done for board_a, but the reload failed: no answer';
const EXPECTED = new RegExp(`${RELOAD_FAILED}[^]*Confirmed flashed: board_a`);
const identity = { state: 'offsets_differ', adapter_serial: '', matched_config: '', config_active: false, control_allowed: false, message: '' };

const services: Record<string, unknown> = {
    '/config/save': { success: true, message: '', validation_errors: [] },
    '/config/activate': { success: true, message: '' },
    '/lucy/hardware_identity': identity,
    '/lucy/calibration/command': { success: true, error: '', message: '', status_json: '{"preset":"calibrated"}' },
};
const ros = fakeRosConnection({
    hardwareYaml: 'actuators:\n  - { id: pan, urdf_joint: pan_joint, offset: 3, default: 3, limit_min: 2, limit_max: 4 }\n',
    services,
});
fakePipeline(ros, () => ({ success: false, message: RELOAD_FAILED, boards_flashed: ['board_a'], errors: ['{"message":"no answer"}'] }));
await ros.setConnection('connected');

after(() => { setImmediate(() => process.exit()); });

test('applying offset trims tells which boards were flashed before the failure', async () => {
    await describeRobot('<robot><ros2_control><joint name="pan_joint"><param name="offset">3</param></joint></ros2_control></robot>');
    let trims!: ReturnType<typeof useOffsetTrims>;
    const Probe = () => {
        trims = useOffsetTrims();
        return null;
    };
    const view = await render(React.createElement(ActiveHardwareRosProvider, null, React.createElement(Probe)));
    assert.ok(await waitFor(() => trims.actuators.length === 1));
    await act(async () => trims.setCorrection('pan_joint', 0.01));
    await act(async () => { await trims.apply(); });
    assert.match(trims.detail, EXPECTED);
    await view.unmount();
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

test('activating the preset of the plugged arm tells which boards were flashed before the failure', async () => {
    services['/lucy/hardware_identity'] = { ...identity, state: 'match', matched_config: 'calibrated' };
    const warning = mock.method(notification, 'warning', () => {});
    const Probe = () => {
        useBootRouting();
        return null;
    };
    const view = await render(React.createElement(MemoryRouter, null, React.createElement(ActiveHardwareRosProvider, null, React.createElement(Probe))));
    assert.ok(await waitFor(() => warning.mock.callCount() > 0));
    assert.match(String(warning.mock.calls[0].arguments[0].description), EXPECTED);
    await view.unmount();
});
