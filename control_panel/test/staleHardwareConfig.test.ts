import { act, render } from './react-harness.ts';
import assert from 'node:assert/strict';
import { test } from 'node:test';
import React from 'react';
import ROSLIB from 'roslib';
import { fakeRosConnection, HARDWARE_YAML } from './fakeRosConnection.ts';
import { HARDWARE_CONFIG } from './fixtures/backendReplies.ts';
import { ActiveHardwareRosProvider, useActiveHardwareRos } from '../src/contexts/ActiveHardwareRosContext.tsx';

async function renderWithSilentConfig() {
    const connection = fakeRosConnection();
    const ros = connection.bridge.rosConnection as ROSLIB.Ros;
    const requests: string[] = [];
    ros.callOnConnection = (message: { op: string; id: string; service?: string }) => {
        if (message.op === 'call_service' && message.service === '/config/get') requests.push(message.id);
    };
    const shown = {} as { current: ReturnType<typeof useActiveHardwareRos> };
    const Probe = () => {
        shown.current = useActiveHardwareRos();
        return null;
    };
    const view = await render(React.createElement(ActiveHardwareRosProvider, null, React.createElement(Probe)));
    const answer = (index: number, reply: object) => act(async () => { ros.emit(requests[index], reply); });
    return {
        connection, requests, shown, view,
        succeed: (index: number) => answer(index, { result: true, values: HARDWARE_CONFIG(HARDWARE_YAML) }),
        fail: (index: number) => answer(index, { result: false, values: 'timed out' }),
    };
}

test('a request lost by a reconnection does not erase the configuration when it fails later', async () => {
    const { connection, requests, shown, view, succeed, fail } = await renderWithSilentConfig();
    await connection.setConnection('connected');
    await connection.setConnection('disconnected');
    await connection.setConnection('connected');
    assert.equal(requests.length, 2);

    await succeed(1);
    const loaded = shown.current.activeHardwareDoc;
    assert.ok(loaded);
    await fail(0);
    assert.equal(shown.current.activeHardwareDoc, loaded);
    assert.equal(shown.current.activeHardwareError, null);
    await connection.setConnection('disconnected');
    await view.unmount();
});

test('a request that fails after the disconnection shows no error', async () => {
    const { connection, shown, view, fail } = await renderWithSilentConfig();
    await connection.setConnection('connected');
    await connection.setConnection('disconnected');
    await fail(0);
    assert.equal(shown.current.activeHardwareError, null);
    await view.unmount();
});

test('the last request still shows its error', async () => {
    const { connection, shown, view, fail } = await renderWithSilentConfig();
    await connection.setConnection('connected');
    await fail(0);
    assert.equal(shown.current.activeHardwareError, 'timed out');
    assert.equal(shown.current.activeHardwareLoading, false);
    await connection.setConnection('disconnected');
    await view.unmount();
});
