/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './react-harness.ts';
import assert from 'node:assert/strict';
import { afterEach, beforeEach, mock, test } from 'node:test';
import { RobotStream } from '../src/Services/api/robotStream.ts';
import { RobotDescriptionHandler } from '../src/Services/ros/handlers/RobotDescription.handler.ts';
import { RosService } from '../src/Services/ros/ros.service.ts';

class FakeSocket {
    static OPEN = 1;
    static last: FakeSocket;
    static opened = 0;
    readyState = FakeSocket.OPEN;
    onmessage: ((event: { data: unknown }) => void) | null = null;
    onclose: (() => void) | null = null;
    constructor() {
        FakeSocket.last = this;
        FakeSocket.opened++;
    }
    close() {
        this.onclose?.();
    }
    receive(message: object) {
        this.onmessage?.({ data: JSON.stringify(message) });
    }
}

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const ros = RosService.getInstance() as unknown as { setConnectionStatus(status: string): void };
let urdf = '<robot name="a"/>';

beforeEach(() => {
    urdf = '<robot name="a"/>';
    Object.assign(globalThis, { WebSocket: FakeSocket });
    globalThis.fetch = (async (url: string) => new Response(url.endsWith('/robot/description') ? urdf : '[]')) as typeof fetch;
    RobotStream.getInstance().connect('ws://test/api/robot/stream');
    FakeSocket.last.receive({ client_id: 'lucy_api_1' });
});

afterEach(() => {
    mock.timers.reset();
    ros.setConnectionStatus('disconnected');
    RobotDescriptionHandler.cleanup();
    RobotStream.cleanup();
});

test('a description announced before the handler exists is still fetched, then each new one', async () => {
    FakeSocket.last.receive({ description: 'changed' });
    const seen: (string | null)[] = [];
    RobotDescriptionHandler.getInstance().subscribe((value) => seen.push(value));
    await settle();
    urdf = '<robot name="b"/>';
    FakeSocket.last.receive({ description: 'changed' });
    await settle();
    assert.deepEqual(seen, [null, '<robot name="a"/>', '<robot name="b"/>']);
});

test('a ROS reconnection brings the description back while the stream stays open', async () => {
    const handler = RobotDescriptionHandler.getInstance();
    FakeSocket.last.receive({ description: 'changed' });
    await settle();
    ros.setConnectionStatus('connected');
    ros.setConnectionStatus('disconnected');
    assert.equal(handler.urdf, null);
    ros.setConnectionStatus('connected');
    await settle();
    assert.equal(handler.urdf, urdf);
});

test('a stream lost while ROS stays connected is reopened and brings the next description', async () => {
    const handler = RobotDescriptionHandler.getInstance();
    ros.setConnectionStatus('connected');
    await settle();
    mock.timers.enable({ apis: ['setTimeout'] });
    const opened = FakeSocket.opened;
    urdf = '<robot name="b"/>';
    FakeSocket.last.close();
    assert.equal(handler.urdf, '<robot name="a"/>');
    mock.timers.tick(2000);
    assert.equal(FakeSocket.opened, opened + 1);
    mock.timers.reset();
    FakeSocket.last.receive({ client_id: 'lucy_api_1' });
    FakeSocket.last.receive({ description: 'changed' });
    await settle();
    assert.equal(handler.urdf, urdf);
});

test('Retry reopens a lost stream at once', () => {
    const handler = RobotDescriptionHandler.getInstance();
    ros.setConnectionStatus('connected');
    FakeSocket.last.close();
    const opened = FakeSocket.opened;
    handler.resubscribe();
    assert.equal(FakeSocket.opened, opened + 1);
});

test('a stream lost with ROS is left to the ROS reconnection', () => {
    mock.timers.enable({ apis: ['setTimeout'] });
    RobotDescriptionHandler.getInstance();
    const opened = FakeSocket.opened;
    FakeSocket.last.close();
    mock.timers.tick(60000);
    assert.equal(FakeSocket.opened, opened);
});

test('a request that is never answered is given up and made again', async () => {
    const answer = globalThis.fetch;
    let asked = 0;
    globalThis.fetch = ((url: string, init?: RequestInit) => {
        if (!url.endsWith('/robot/description') || ++asked > 1) return answer(url, init);
        return init?.signal?.aborted ? Promise.reject(init.signal.reason) : new Promise(() => undefined);
    }) as typeof fetch;
    const timeout = mock.method(AbortSignal, 'timeout', () => AbortSignal.abort());
    const handler = RobotDescriptionHandler.getInstance();
    mock.timers.enable({ apis: ['setTimeout'] });
    ros.setConnectionStatus('connected');
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(handler.urdf, null);
    mock.timers.tick(2000);
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(handler.urdf, urdf);
    timeout.mock.restore();
});
