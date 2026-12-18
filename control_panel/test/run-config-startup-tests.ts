/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { render, waitFor } from './react-harness.ts';
import assert from 'node:assert/strict';
import React from 'react';
import ROSLIB from 'roslib';
import { HARDWARE_YAML } from './fakeRosBridge.ts';

type FakeCall = { op: string; id?: string; service?: string };

const { RosBridgeService } = await import('../src/Services/ros/ros.service.ts');
const { ActiveHardwareRosProvider, useActiveHardwareRos } = await import('../src/contexts/ActiveHardwareRosContext.tsx');

const NOT_SEEN_YET = 2;
let configCalls = 0;
const fakeRos = new ROSLIB.Ros({});
fakeRos.callOnConnection = (call: FakeCall) => {
    if (call.op !== 'call_service' || call.service !== '/config/get') return;
    configCalls += 1;
    const reply = configCalls <= NOT_SEEN_YET
        ? { result: false, values: 'Service /config/get does not exist' }
        : { result: true, values: { success: true, robot_package: 'inmoov_urdf', config_yaml: HARDWARE_YAML, config_name: 'active' } };
    queueMicrotask(() => fakeRos.emit(call.id!, reply));
};
const bridge = RosBridgeService.getInstance();
(bridge as unknown as { ros: ROSLIB.Ros }).ros = fakeRos;
(bridge as unknown as { setConnectionStatus(status: string): void }).setConnectionStatus('connected');

const errorsShown: string[] = [];
let loadedConfig = '';
function Probe() {
    const { activeHardwareError, activeHardwareDoc, activeHardwareConfigName } = useActiveHardwareRos();
    if (activeHardwareError) errorsShown.push(activeHardwareError);
    if (activeHardwareDoc) loadedConfig = activeHardwareConfigName;
    return null;
}

const page = await render(React.createElement(ActiveHardwareRosProvider, null, React.createElement(Probe)));
try {
    assert.ok(
        await waitFor(() => loadedConfig === 'active', 5000),
        'a config service the restarted rosbridge does not see yet is loaded once it does',
    );
    assert.equal(configCalls, NOT_SEEN_YET + 1, 'the config is asked again until rosbridge sees the service');
    assert.deepEqual(errorsShown, [], 'no config error is shown while rosbridge is still discovering the service');
} finally {
    await page.unmount();
}

console.log('config startup tests passed');
process.exit(0);
