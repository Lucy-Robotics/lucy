import { test } from 'node:test';
import assert from 'node:assert/strict';
import { LucydClient, type LucydConnectionStatus } from '../src/Services/lucyd/client.ts';
import type { LucydTransport } from '../src/Services/lucyd/transport.ts';
import { PROTO_VERSION, type ClientRequest, type LucydEvent, type ServerMessage } from '../src/Services/lucyd/types.ts';

class FakeTransport implements LucydTransport {
    sent: ClientRequest[] = [];
    closed = false;
    private messageCallbacks: ((message: ServerMessage) => void)[] = [];
    private closeCallbacks: (() => void)[] = [];

    send(message: ClientRequest): void {
        this.sent.push(message);
    }
    onMessage(callback: (message: ServerMessage) => void): void {
        this.messageCallbacks.push(callback);
    }
    onClose(callback: () => void): void {
        this.closeCallbacks.push(callback);
    }
    close(): void {
        this.closed = true;
        this.emitClose();
    }
    emit(message: ServerMessage): void {
        for (const callback of this.messageCallbacks) callback(message);
    }
    emitClose(): void {
        for (const callback of this.closeCallbacks) callback();
    }
}

const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

interface Rig {
    client: LucydClient;
    transports: FakeTransport[];
    scheduled: { delay: number; callback: () => void }[];
    statuses: LucydConnectionStatus[];
    errors: string[];
    events: LucydEvent[];
}

function rig(): Rig {
    const transports: FakeTransport[] = [];
    const scheduled: { delay: number; callback: () => void }[] = [];
    const statuses: LucydConnectionStatus[] = [];
    const errors: string[] = [];
    const events: LucydEvent[] = [];
    const client = new LucydClient({
        transportFactory: () => {
            const transport = new FakeTransport();
            transports.push(transport);
            return transport;
        },
        schedule: (delay, callback) => {
            scheduled.push({ delay, callback });
        },
    });
    client.onStatusChange((status) => statuses.push(status));
    client.onError((error) => errors.push(error));
    client.onEvent((event) => events.push(event));
    return { client, transports, scheduled, statuses, errors, events };
}

async function answerHandshake(transport: FakeTransport, proto: number = PROTO_VERSION): Promise<void> {
    const hello = transport.sent.find((message) => message.cmd === 'hello');
    assert.ok(hello, 'hello was sent');
    transport.emit({
        type: 'response',
        id: hello.id,
        reply: { kind: 'hello', daemon_version: '0.1.0', proto, workspace: '/w', phase: 'running' },
    });
    await tick();
    const subscribe = transport.sent.find((message) => message.cmd === 'subscribe');
    assert.ok(subscribe, 'subscribe was sent after hello');
    transport.emit({ type: 'response', id: subscribe.id, reply: { kind: 'done' } });
}

test('start sends hello then subscribe, checks the protocol version and reports connected', async () => {
    const { client, transports, statuses } = rig();
    const started = client.start();
    const transport = transports[0];
    assert.deepEqual(transport.sent[0], { id: 1, cmd: 'hello', proto: PROTO_VERSION });
    await answerHandshake(transport);
    await started;
    assert.deepEqual(transport.sent[1], { id: 2, cmd: 'subscribe' });
    assert.deepEqual(statuses, ['connecting', 'connected']);
    assert.equal(client.getStatus(), 'connected');
    client.stop();
});

test('a protocol mismatch is reported and nothing is subscribed', async () => {
    const { client, transports, errors } = rig();
    const started = client.start();
    const transport = transports[0];
    const hello = transport.sent.find((message) => message.cmd === 'hello')!;
    transport.emit({
        type: 'response',
        id: hello.id,
        reply: { kind: 'hello', daemon_version: '0.1.0', proto: PROTO_VERSION + 1, workspace: '/w', phase: 'running' },
    });
    await tick();
    assert.ok(
        errors.some((error) => error.includes(`protocol v${PROTO_VERSION + 1}`)),
        `expected a version error, got ${errors}`,
    );
    assert.ok(!transport.sent.some((message) => message.cmd === 'subscribe'));
    void started.catch(() => undefined);
    client.stop();
});

test('requests are correlated by id, unknown ids are ignored and events are dispatched', async () => {
    const { client, transports, events } = rig();
    const started = client.start();
    await answerHandshake(transports[0]);
    await started;

    const transport = transports[0];
    const pending = client.request({ cmd: 'list' });
    const id = transport.sent.at(-1)!.id;
    transport.emit({ type: 'event', event: 'state', unit: 'demo.svc', state: 'active' });
    transport.emit({ type: 'response', id: id + 100, error: 'stray' });
    transport.emit({ type: 'response', id, reply: { kind: 'modules', modules: [] } });

    const reply = await pending;
    assert.equal(reply.kind, 'modules');
    assert.deepEqual(events, [{ event: 'state', unit: 'demo.svc', state: 'active' }]);
    client.stop();
});

test('an error response rejects its request', async () => {
    const { client, transports } = rig();
    const started = client.start();
    await answerHandshake(transports[0]);
    await started;

    const pending = client.request({ cmd: 'shutdown' });
    const id = transports[0].sent.at(-1)!.id;
    transports[0].emit({ type: 'response', id, error: '`shutdown` is not allowed on this transport' });
    await assert.rejects(pending, /not allowed/);
    client.stop();
});

test('a close rejects pending requests, reports unreachable and reconnects with a growing delay', async () => {
    const { client, transports, scheduled, statuses } = rig();
    const started = client.start();
    await answerHandshake(transports[0]);
    await started;

    const pending = client.request({ cmd: 'list' });
    transports[0].emitClose();
    await assert.rejects(pending, /closed/);
    assert.equal(client.getStatus(), 'unreachable');
    assert.equal(scheduled.at(-1)!.delay, 500);

    scheduled.at(-1)!.callback(); // first reconnect attempt
    assert.equal(transports.length, 2);
    assert.equal(client.getStatus(), 'connecting');

    transports[1].emitClose(); // second failure before any success: the delay grows
    assert.equal(scheduled.at(-1)!.delay, 1000);

    scheduled.at(-1)!.callback(); // third transport
    await answerHandshake(transports[2]);
    await tick();
    assert.equal(client.getStatus(), 'connected');
    assert.deepEqual(statuses, ['connecting', 'connected', 'unreachable', 'connecting', 'unreachable', 'connecting', 'connected']);
    client.stop();
});

test('request rejects immediately when not connected', async () => {
    const { client } = rig();
    await assert.rejects(client.request({ cmd: 'list' }), /unreachable/);
});
