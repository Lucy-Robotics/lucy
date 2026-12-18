/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { afterEach, beforeEach, test } from 'node:test';
import { decodeJointFrame, encodeJointFrame } from '../src/Services/api/jointFrame.ts';
import { RobotStream } from '../src/Services/api/robotStream.ts';

class FakeSocket {
    static OPEN = 1;
    static last: FakeSocket;
    readyState = FakeSocket.OPEN;
    binaryType = '';
    sent: (string | ArrayBuffer)[] = [];
    onmessage: ((event: { data: unknown }) => void) | null = null;
    onclose: (() => void) | null = null;
    constructor() {
        FakeSocket.last = this;
    }
    send(data: string | ArrayBuffer) {
        this.sent.push(data);
    }
    close() {
        this.onclose?.();
    }
    receive(data: unknown) {
        this.onmessage?.({ data });
    }
}

const JOINTS = ['shoulder', 'elbow', 'wrist'];
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

async function openStream(): Promise<{ stream: RobotStream; socket: FakeSocket }> {
    const stream = RobotStream.getInstance();
    stream.connect('ws://test/api/robot/stream');
    const socket = FakeSocket.last;
    socket.receive(JSON.stringify({ client_id: 'lucy_api_1' }));
    await settle();
    socket.receive(encodeJointFrame({ seq: 1, tUs: 0, durationMs: 0, joints: [0.1, 0.2, 0.3] }));
    return { stream, socket };
}

beforeEach(() => {
    Object.assign(globalThis, { WebSocket: FakeSocket });
    globalThis.fetch = (async () => new Response(JSON.stringify(JOINTS))) as typeof fetch;
});

afterEach(() => RobotStream.cleanup());

test('the stream is not open until the server names the client', () => {
    const stream = RobotStream.getInstance();
    stream.connect('ws://test/api/robot/stream');
    assert.equal(stream.isOpen, false);
    assert.equal(stream.sendTarget(new Map([['shoulder', 1]]), 50), false);
});

test('a target lists every joint in the API order, the others at their latest state', async () => {
    const { stream, socket } = await openStream();
    assert.equal(stream.sendTarget(new Map([['elbow', 1.5]]), 50), true);
    const sent = decodeJointFrame(socket.sent.at(-1) as ArrayBuffer);
    assert.deepEqual(sent?.joints.map((j) => Math.round(j * 10) / 10), [0.1, 1.5, 0.3]);
    assert.equal(sent?.durationMs, 50);
});

test('a target is refused before any joint state names its other joints', async () => {
    const stream = RobotStream.getInstance();
    stream.connect('ws://test/api/robot/stream');
    FakeSocket.last.receive(JSON.stringify({ client_id: 'lucy_api_1' }));
    await settle();
    assert.equal(stream.sendTarget(new Map([['elbow', 1.5]]), 50), false);
});

test('a control request resolves with the refusal reason', async () => {
    const { stream, socket } = await openStream();
    const reply = stream.requestControl(true);
    assert.equal(socket.sent.at(-1), 'acquire');
    socket.receive(JSON.stringify({ active_client: '', refused: 'servos are not powered' }));
    assert.deepEqual(await reply, { active_client: '', refused: 'servos are not powered' });
});

test('a delegation request names the module and resolves with the answer', async () => {
    const { stream, socket } = await openStream();
    const granted = stream.delegate('teleop_leader');
    assert.equal(socket.sent.at(-1), 'delegate teleop_leader');
    socket.receive(JSON.stringify({ delegate: 'teleop_leader', refused: '' }));
    assert.deepEqual(await granted, { delegate: 'teleop_leader', refused: '' });
    const ended = stream.delegate(null);
    assert.equal(socket.sent.at(-1), 'undelegate');
    socket.receive(JSON.stringify({ delegate: '', refused: '' }));
    assert.deepEqual(await ended, { delegate: '', refused: '' });
});

test('closing the socket clears the client and answers pending requests', async () => {
    const { stream, socket } = await openStream();
    const reply = stream.requestControl(true);
    socket.close();
    assert.equal(await reply, null);
    assert.equal(stream.clientId, '');
});

test('switching robot closes the old stream and sends nothing more to it', async () => {
    const { stream, socket: old } = await openStream();
    let closed = false;
    old.close = () => { closed = true; };
    const sentToOld = old.sent.length;
    stream.connect('ws://test/api-port/21001/robot/stream');
    assert.equal(closed, true);
    assert.equal(stream.isOpen, false);
    assert.equal(stream.sendTarget(new Map([['elbow', 1.5]]), 50), false);
    assert.equal(old.sent.length, sentToOld);
    assert.equal(stream.basePath, '/api-port/21001');
    const current = FakeSocket.last;
    current.receive(JSON.stringify({ client_id: 'lucy_api_2' }));
    old.receive(JSON.stringify({ client_id: 'lucy_api_1' }));
    old.onclose?.();
    assert.equal(stream.clientId, 'lucy_api_2');
    assert.equal(stream.isOpen, true);
});

test('a joint order still loading for the old robot is not used for the new one', async () => {
    const answers: ((names: string[]) => void)[] = [];
    globalThis.fetch = (() => new Promise((resolve) => {
        answers.push((names) => resolve(new Response(JSON.stringify(names))));
    })) as typeof fetch;
    const stream = RobotStream.getInstance();
    stream.connect('ws://test/api/robot/stream');
    FakeSocket.last.receive(JSON.stringify({ client_id: 'a' }));
    stream.connect('ws://test/api-port/21001/robot/stream');
    const socket = FakeSocket.last;
    socket.receive(JSON.stringify({ client_id: 'b' }));
    answers[1](['x']);
    await settle();
    answers[0](JOINTS);
    await settle();
    socket.receive(encodeJointFrame({ seq: 1, tUs: 0, durationMs: 0, joints: [0.5] }));
    assert.equal(stream.sendTarget(new Map([['x', 1]]), 50), true);
});
