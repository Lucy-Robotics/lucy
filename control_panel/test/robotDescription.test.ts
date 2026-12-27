/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './react-harness.ts';
import assert from 'node:assert/strict';
import { afterEach, beforeEach, test } from 'node:test';
import { RobotStream } from '../src/Services/api/robotStream.ts';
import { RobotDescriptionHandler } from '../src/Services/ros/handlers/RobotDescription.handler.ts';
import { RosService } from '../src/Services/ros/ros.service.ts';

class FakeSocket {
    static OPEN = 1;
    static last: FakeSocket;
    readyState = FakeSocket.OPEN;
    onmessage: ((event: { data: unknown }) => void) | null = null;
    onclose: (() => void) | null = null;
    constructor() {
        FakeSocket.last = this;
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
