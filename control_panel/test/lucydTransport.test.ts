import { test } from 'node:test';
import assert from 'node:assert/strict';
import { WebSocketTransport, lucydWebSocketUrl } from '../src/Services/lucyd/transport.ts';
import type { ServerMessage } from '../src/Services/lucyd/types.ts';

/** Minimal WebSocket stand-in: CONNECTING until open() is called. */
class FakeWebSocket {
    static readonly CONNECTING = 0;
    static readonly OPEN = 1;
    static readonly CLOSING = 2;
    static readonly CLOSED = 3;
    static instances: FakeWebSocket[] = [];

    readonly CONNECTING = 0;
    readonly OPEN = 1;
    readonly CLOSING = 2;
    readonly CLOSED = 3;

    readyState = 0;
    sent: string[] = [];
    url: string;
    onopen: (() => void) | null = null;
    onmessage: ((event: { data: unknown }) => void) | null = null;
    onclose: (() => void) | null = null;

    constructor(url: string) {
        this.url = url;
        FakeWebSocket.instances.push(this);
    }

    send(text: string): void {
        if (this.readyState !== 1) throw new Error('send while not OPEN');
        this.sent.push(text);
    }

    close(): void {
        this.readyState = 3;
        this.onclose?.();
    }

    open(): void {
        this.readyState = 1;
        this.onopen?.();
    }

    receive(message: ServerMessage): void {
        this.onmessage?.({ data: JSON.stringify(message) });
    }
}

function withFakeWebSocket(run: () => void): void {
    const RealWebSocket = globalThis.WebSocket;
    FakeWebSocket.instances = [];
    globalThis.WebSocket = FakeWebSocket as unknown as typeof WebSocket;
    try {
        run();
    } finally {
        globalThis.WebSocket = RealWebSocket;
    }
}

test('messages sent while CONNECTING are queued and flushed on open', () => {
    withFakeWebSocket(() => {
        const transport = new WebSocketTransport('ws://panel.test/lucyd');
        transport.send({ id: 1, cmd: 'hello', proto: 2 });
        const socket = FakeWebSocket.instances[0];
        assert.equal(socket.sent.length, 0, 'nothing sent before open');
        socket.open();
        assert.deepEqual(JSON.parse(socket.sent[0]), { id: 1, cmd: 'hello', proto: 2 });
        transport.send({ id: 2, cmd: 'list' });
        assert.equal(socket.sent.length, 2, 'open socket sends directly');
    });
});

test('messages sent after close are dropped', () => {
    withFakeWebSocket(() => {
        const transport = new WebSocketTransport('ws://panel.test/lucyd');
        const socket = FakeWebSocket.instances[0];
        socket.open();
        transport.send({ id: 1, cmd: 'list' });
        socket.close();
        transport.send({ id: 2, cmd: 'list' });
        assert.equal(socket.sent.length, 1);
    });
});

test('incoming frames are parsed and dispatched, undecodable ones skipped, close is forwarded', () => {
    withFakeWebSocket(() => {
        const transport = new WebSocketTransport('ws://panel.test/lucyd');
        const socket = FakeWebSocket.instances[0];
        const received: ServerMessage[] = [];
        let closed = 0;
        transport.onMessage((message) => received.push(message));
        transport.onClose(() => closed++);
        socket.open();
        socket.receive({ type: 'response', id: 1, reply: { kind: 'done' } });
        socket.onmessage?.({ data: 'not json' });
        socket.receive({ type: 'event', event: 'reloaded' });
        assert.deepEqual(received, [
            { type: 'response', id: 1, reply: { kind: 'done' } },
            { type: 'event', event: 'reloaded' },
        ]);
        socket.close();
        assert.equal(closed, 1);
    });
});

test('lucydWebSocketUrl targets the ^/lucyd proxy on the page origin', () => {
    const realWindow = (globalThis as { window?: unknown }).window;
    (globalThis as { window?: unknown }).window = { location: { protocol: 'http:', host: 'localhost:4004' } };
    try {
        assert.equal(lucydWebSocketUrl(), 'ws://localhost:4004/lucyd');
    } finally {
        (globalThis as { window?: unknown }).window = realWindow;
    }
});
