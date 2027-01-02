/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, render, wait, waitFor } from './react-harness.ts';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { HARDWARE_CONFIG } from './fixtures/backendReplies.ts';

const { ActiveHardwareRosProvider } = await import('../src/contexts/ActiveHardwareRosContext.tsx');
const { JointEffortDebug } = await import('../src/Components/JointEffortDebug.tsx');
const { MotorOverheatContext } = await import('../src/contexts/MotorOverheatContext.ts');
const { overheatMock } = await import('../src/Services/overheatMock.ts');

const ACTUATORS_YAML = `
boards:
  arm:
    controller: { name: arm_controller }
actuators:
  - { id: pitch, board: arm, virtual_pin: 0, urdf_joint: Pitch, model: sts3215/12v_345 }
  - { id: elbow, board: arm, virtual_pin: 1, urdf_joint: Elbow, model: sts3215/7v4_345 }
  - { id: jaw, board: arm, virtual_pin: 2, urdf_joint: Jaw }
`;
const ACTUATOR_MODELS_YAML = `
sts3215/12v_345: { stall_torque_nm: 2.94, stall_current_a: 2.7 }
sts3215/7v4_345: { stall_torque_nm: 1.91, stall_current_a: 2.5 }
`;
const connection = fakeRosConnection({
    services: { '/config/get': { ...HARDWARE_CONFIG(ACTUATORS_YAML), actuator_models_yaml: ACTUATOR_MODELS_YAML } },
});

const overheat = { temperatures: new Map([['Pitch', 44], ['Elbow', 31]]), trippedJoints: new Set<string>(), canContinue: false, continueWithOverheat: () => {} };
const panel = await render(React.createElement(ActiveHardwareRosProvider, null,
    React.createElement(MotorOverheatContext.Provider, { value: overheat }, React.createElement(JointEffortDebug, { isConnected: true }))));
await connection.setConnection('connected');
assert.equal(panel.container.querySelector('table'), null, 'no table before the first reading');
const button = (label: string) => [...panel.container.querySelectorAll('button')].find((b) => b.textContent === label) as HTMLButtonElement;
assert.ok(await waitFor(() => button('OVERHEAT 52') !== undefined), 'a robot that reports no temperature can be overheated too');

await connection.receiveMessage('/dynamic_joint_states', {
    joint_names: ['Pitch', 'Elbow', 'Jaw'],
    interface_values: [
        { interface_names: ['load', 'current', 'effort', 'temperature', 'voltage'], values: [0.25, 2.7, 1.5, 45, 12.2] },
        { interface_names: ['load', 'current', 'effort', 'temperature', 'voltage'], values: [-0.05, 2.5, 0, 30, 0] },
        { interface_names: ['load', 'current'], values: [0, 1] },
    ],
});
assert.ok(await waitFor(() => panel.container.querySelectorAll('tbody tr').length === 3), 'one row per joint once readings arrive');
const cells = (row: number) => [...panel.container.querySelectorAll('tbody tr')[row].querySelectorAll('td')].map((cell) => cell.textContent);
assert.deepEqual(cells(0), ['Pitch', '0.250', '2.700', '1.500', '2.940', '45', '44', '12.2'], 'a row shows load, current, effort, I×Kt, raw and median temperature, and supply voltage');
assert.equal(cells(1)[4], '1.910', 'I×Kt uses the servo fitted on the joint');
assert.equal(cells(2)[4], '-', 'no I×Kt for a joint whose actuator has no known model');

assert.ok(button('CLEAR').disabled, 'nothing to clear before a mock');
await act(async () => button('OVERHEAT 52').click());
assert.deepEqual([...overheatMock.get()], [['Pitch', 52]], 'a mock button overheats the selected joint');
await act(() => wait(0));
assert.ok(!button('CLEAR').disabled, 'a running mock can be cleared');
await act(async () => button('CLEAR').click());
assert.equal(overheatMock.get().size, 0, 'clear stops every mock');
await panel.unmount();

console.log('debug panel tests passed');
process.exit(0);
