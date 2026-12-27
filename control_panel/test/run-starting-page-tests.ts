/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, render, renderHook } from './react-harness.ts';
import assert from 'node:assert/strict';
import React from 'react';
import ROSLIB from 'roslib';

const { RosService } = await import('../src/Services/ros/ros.service.ts');
const { parseStackStatus } = await import('../src/Utils/stackStatus.ts');
const { useStackStatus } = await import('../src/hooks/useStackStatus.ts');
const { RobotControlPanel } = await import('../src/Pages/RobotControlPanel.tsx');
const { ActiveHardwareRosProvider } = await import('../src/contexts/ActiveHardwareRosContext.tsx');
const { PaginatedCategoriesProvider } = await import('../src/contexts/PaginatedCategoriesContext.tsx');

const STATUS_TOPIC = '/lucy/stack_status';
const status = (label: string, extra: object = {}) => JSON.stringify({
    robot: 'inmoov_urdf', status: 'loading', ready: false, index: 5, total: 8, label, ...extra,
});

assert.deepEqual(parseStackStatus(status('Starting control supervisor')), {
    robot: 'inmoov_urdf', status: 'loading', ready: false, label: 'Starting control supervisor',
}, 'a launcher stage is read as is');
for (const [bad, why] of [
    [42, 'a non-string message'],
    ['{', 'broken JSON'],
    [status('Extra', { status: 'booting' }), 'an unknown stack state'],
    [status('Extra', { ready: 'yes' }), 'a non-boolean ready flag'],
] as const) {
    assert.equal(parseStackStatus(bad), null, `${why} is ignored`);
}

const bridge = RosService.getInstance();
bridge.ros = null;
const withoutRos = await renderHook(() => useStackStatus(true), undefined);
assert.equal(withoutRos.result.current, null, 'a connected flag without a ROS socket reads no status');
await withoutRos.unmount();

const fakeRos = new ROSLIB.Ros({});
const ops: string[] = [];
fakeRos.callOnConnection = (message: { op: string; topic: string }) => { ops.push(`${message.op} ${message.topic}`); };
bridge.ros = fakeRos;

const hook = await renderHook(({ connected }: { connected: boolean }) => useStackStatus(connected), { connected: false });
assert.equal(hook.result.current, null, 'no status before the bridge connects');
assert.equal(ops.length, 0, 'nothing is subscribed before the bridge connects');
await hook.rerender({ connected: true });
assert.ok(ops.includes(`subscribe ${STATUS_TOPIC}`), 'connecting subscribes to the stack status');
await act(async () => { fakeRos.emit(STATUS_TOPIC, { data: status('Building robot model') }); });
assert.equal(hook.result.current?.label, 'Building robot model', 'each stage message updates the status');
const building = hook.result.current;
await act(async () => { fakeRos.emit(STATUS_TOPIC, { data: status('Building robot model') }); });
assert.equal(hook.result.current, building, 'a republished stage keeps the same status, so the page does not re-render');
await act(async () => { fakeRos.emit(STATUS_TOPIC, { data: 'garbage' }); });
assert.equal(hook.result.current, null, 'a malformed message clears the status');
await act(async () => { fakeRos.emit(STATUS_TOPIC, { data: status('Starting controller manager') }); });
await hook.rerender({ connected: false });
assert.equal(hook.result.current, null, 'disconnecting clears the status');
assert.ok(ops.includes(`unsubscribe ${STATUS_TOPIC}`), 'disconnecting unsubscribes');
await hook.unmount();

const setBridgeStatus = (next: string) => act(async () => {
    (bridge as unknown as { setConnectionStatus: (s: string) => void }).setConnectionStatus(next);
});
const panel = await render(React.createElement(PaginatedCategoriesProvider, null,
    React.createElement(ActiveHardwareRosProvider, null, React.createElement(RobotControlPanel))));
const text = () => panel.container.textContent!;
const isWaiting = () => panel.container.querySelector('.joint-skeleton') !== null;
assert.ok(isWaiting(), 'the control page shows its layout with placeholders while the bridge is down');
assert.match(text(), /Connecting to Lucy/, 'the toolbar says what is awaited');

sessionStorage.setItem('lucy-stopped', '1');
await setBridgeStatus('connecting');
assert.match(text(), /LUCY IS STOPPED.*Run lucy in a terminal/, 'after a stop the page says Lucy is stopped and how to start it');
sessionStorage.removeItem('lucy-stopped');

await setBridgeStatus('connected');
await act(async () => { fakeRos.emit(STATUS_TOPIC, { data: status('Building robot model') }); });
assert.match(text(), /Starting InMoov/, 'the toolbar names the robot the core is starting');
assert.doesNotMatch(text(), /Building robot model/, 'no technical step is named');
await setBridgeStatus('disconnected');
assert.ok(isWaiting() && /Connecting to Lucy/.test(text()), 'losing the bridge brings the placeholders back');
await panel.unmount();

console.log('starting page tests passed');
process.exit(0);
