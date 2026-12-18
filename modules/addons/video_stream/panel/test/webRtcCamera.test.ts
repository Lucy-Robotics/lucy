/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import '@panel-test/react-harness.ts';
import { afterEach, beforeEach, mock, test } from 'node:test';
import assert from 'node:assert/strict';
import { CONNECT_TIMEOUT_MS, REOPEN_MS, WebRtcCamera } from '../webRtcCamera.ts';

class FakePeer {
    static opened: FakePeer[] = [];
    connectionState = 'new';
    closed = false;
    localDescription: { sdp: string } | null = null;
    answer: string | null = null;
    onconnectionstatechange: (() => void) | null = null;
    constructor() {
        FakePeer.opened.push(this);
    }
    addTransceiver() {
        return { receiver: {} };
    }
    async createOffer() {
        return { sdp: 'offer' };
    }
    async setLocalDescription(description: { sdp: string }) {
        this.localDescription = description;
    }
    async setRemoteDescription({ sdp }: { sdp: string }) {
        this.answer = sdp;
    }
    close() {
        this.closed = true;
    }
    become(state: string) {
        this.connectionState = state;
        this.onconnectionstatechange?.();
    }
}

const real = { peer: globalThis.RTCPeerConnection, fetch: globalThis.fetch };
let asked: string[] = [];
let status = 200;
let networkUp = true;
let unavailable = 0;
let camera: WebRtcCamera | null = null;

const settle = async () => {
    for (let i = 0; i < 20; i++) await Promise.resolve();
};

async function openCamera() {
    camera = new WebRtcCamera('/front/compressed', { onVideo: () => {}, onUnavailable: () => { unavailable++; } });
    await settle();
}

beforeEach(() => {
    mock.timers.enable({ apis: ['setTimeout'] });
    FakePeer.opened = [];
    asked = [];
    status = 200;
    networkUp = true;
    unavailable = 0;
    globalThis.RTCPeerConnection = FakePeer as unknown as typeof RTCPeerConnection;
    globalThis.fetch = (async (url: string, request: RequestInit) => {
        asked.push(`${url} ${request.body}`);
        if (!networkUp) throw new TypeError('network down');
        return new Response('answer', { status });
    }) as typeof fetch;
});

afterEach(() => {
    camera?.close();
    mock.timers.reset();
    globalThis.RTCPeerConnection = real.peer;
    globalThis.fetch = real.fetch;
});

test('the camera sends its offer for the topic and takes the answer', async () => {
    await openCamera();
    assert.deepEqual(asked, ['/api/stream/webrtc?topic=%2Ffront%2Fcompressed offer']);
    assert.equal(FakePeer.opened[0].answer, 'answer');
    assert.equal(unavailable, 0);
});

test('without the addon the viewer is told at once', async () => {
    status = 404;
    await openCamera();
    assert.equal(unavailable, 1);
    assert.equal(FakePeer.opened[0].closed, true);
});

test('a connection that never opens is given up after the timeout', async () => {
    await openCamera();
    mock.timers.tick(CONNECT_TIMEOUT_MS);
    assert.equal(unavailable, 1);
});

test('a connection that worked reopens by itself while the network is down', async () => {
    await openCamera();
    FakePeer.opened[0].become('connected');
    mock.timers.tick(CONNECT_TIMEOUT_MS);
    FakePeer.opened[0].become('disconnected');
    mock.timers.tick(REOPEN_MS);
    await settle();
    assert.equal(FakePeer.opened.length, 2);
    networkUp = false;
    FakePeer.opened[1].become('failed');
    mock.timers.tick(REOPEN_MS);
    await settle();
    mock.timers.tick(REOPEN_MS);
    await settle();
    assert.equal(FakePeer.opened.length, 4);
    assert.equal(unavailable, 0);
});

test('an addon that stops while the camera is shown gives way to the other player', async () => {
    await openCamera();
    FakePeer.opened[0].become('connected');
    status = 503;
    FakePeer.opened[0].become('disconnected');
    mock.timers.tick(REOPEN_MS);
    await settle();
    assert.equal(unavailable, 1);
});

test('a closed viewer opens nothing more', async () => {
    await openCamera();
    FakePeer.opened[0].become('connected');
    FakePeer.opened[0].become('disconnected');
    camera?.close();
    mock.timers.tick(REOPEN_MS * 2);
    await settle();
    assert.equal(FakePeer.opened.length, 1);
});
