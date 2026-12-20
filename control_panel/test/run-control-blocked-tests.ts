/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

globalThis.window ??= {
    location: { protocol: 'http:', host: 'localhost' },
    addEventListener: () => {},
    removeEventListener: () => {},
} as unknown as Window;
globalThis.localStorage ??= { getItem: () => null, setItem: () => {} } as unknown as Storage;
globalThis.sessionStorage ??= { getItem: () => null, setItem: () => {}, removeItem: () => {} } as unknown as Storage;

import assert from 'node:assert/strict';
import ROSLIB from 'roslib';

const { RosService } = await import('../src/Services/ros/ros.service.ts');
const { ControlModeHandler } = await import('../src/Services/ros/handlers/ControlMode.handler.ts');

const fakeRos = new ROSLIB.Ros({});
fakeRos.callOnConnection = () => {};
const bridge = RosService.getInstance() as unknown as {
    ros: ROSLIB.Ros | null;
    setConnectionStatus: (status: 'connected') => void;
};
bridge.ros = fakeRos;
bridge.setConnectionStatus('connected');

const handler = ControlModeHandler.getInstance();
const reasons: string[] = [];
const stop = handler.onBlockedChanged((reason) => reasons.push(reason));

assert.equal(handler.blockedReason, '', 'no reason is known before the robot publishes one');

fakeRos.emit('/lucy/control_blocked', { data: '' });
assert.deepEqual(reasons, [], 'an empty reason that matches the default does not fire');

fakeRos.emit('/lucy/control_blocked', { data: 'the arm is not answering, check its USB cable' });
fakeRos.emit('/lucy/control_blocked', { data: 'the arm is not answering, check its USB cable' });
assert.deepEqual(reasons, ['the arm is not answering, check its USB cable'], 'a repeated identical reason fires once');
assert.equal(handler.blockedReason, 'the arm is not answering, check its USB cable');

fakeRos.emit('/lucy/control_blocked', { data: '' });
assert.deepEqual(reasons.slice(1), [''], 'clearing the reason fires with an empty string');
assert.equal(handler.blockedReason, '');

stop();
fakeRos.emit('/lucy/control_blocked', { data: 'servos are not powered' });
assert.equal(reasons.length, 2, 'a cleaned-up listener is no longer called');

console.log('control blocked tests passed');
process.exit(0);
