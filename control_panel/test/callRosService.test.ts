import './react-harness.ts';
import assert from 'node:assert/strict';
import { afterEach, beforeEach, test } from 'node:test';
import ROSLIB from 'roslib';
import { RobotStream } from '../src/Services/api/robotStream.ts';
import { callRosService } from '../src/Services/ros/callRosService.ts';
import { ControlModeHandler } from '../src/Services/ros/handlers/ControlMode.handler.ts';
import { RosService } from '../src/Services/ros/ros.service.ts';

let calls: { args: Record<string, unknown> }[] = [];
let refusals: string[] = [];
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

function useBridge(reply: { result: boolean; values: unknown } | null, connected = true) {
    const ros = new ROSLIB.Ros({});
    ros.callOnConnection = (call: { op: string; id: string; args: Record<string, unknown> }) => {
        if (call.op !== 'call_service') return;
        calls.push(call);
        if (reply) queueMicrotask(() => ros.emit(call.id, reply));
    };
    (RosService.getInstance() as unknown as { ros: ROSLIB.Ros | null }).ros = connected ? ros : null;
}

beforeEach(() => {
    calls = [];
    refusals = [];
    ControlModeHandler.getInstance().onControlRefused((reason) => refusals.push(reason));
});

afterEach(() => {
    ControlModeHandler.cleanup();
    RobotStream.cleanup();
});

test('a silent service rejects once its delay is over', async () => {
    useBridge(null);
    await assert.rejects(callRosService('/slow', 'x/srv/Slow', {}, { timeoutMs: 5 }), { message: 'Service /slow timed out after 5ms' });
});

test('a failure without a message still says which service failed', async () => {
    useBridge({ result: false, values: '' });
    await assert.rejects(callRosService('/broken', 'x/srv/Broken', {}), { message: 'Service /broken failed.' });
});

for (const [values, reason] of [['no control node', 'no control node'], ['', 'the control service failed']]) {
    test(`a failed control service gives "${reason}" once, and release stays silent`, async () => {
        useBridge({ result: false, values });
        ControlModeHandler.getInstance().takeControl();
        await settle();
        assert.deepEqual(refusals, [reason]);
        ControlModeHandler.getInstance().releaseControl();
        await settle();
        assert.deepEqual(refusals, [reason]);
        assert.deepEqual(calls.map(({ args }) => args.acquire), [true, false]);
    });
}

test('taking control without a connection says so and sends nothing', () => {
    useBridge(null, false);
    ControlModeHandler.getInstance().takeControl();
    ControlModeHandler.getInstance().releaseControl();
    assert.deepEqual(refusals, ['not connected to Lucy']);
    assert.deepEqual(calls, []);
});

test('a connection closed before the answer says so and does not try the ROS service', async () => {
    useBridge(null);
    const stream = RobotStream.getInstance();
    Object.assign(stream, { _clientId: 'lucy_api_1', socket: { readyState: WebSocket.OPEN, send() {}, close() {} } });
    ControlModeHandler.getInstance().takeControl();
    ControlModeHandler.getInstance().releaseControl();
    (stream as unknown as { reset(): void }).reset();
    await settle();
    assert.deepEqual(refusals, ['the connection to Lucy closed before it answered']);
    assert.deepEqual(calls, []);
});
