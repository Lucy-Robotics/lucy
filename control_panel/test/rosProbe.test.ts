import assert from 'node:assert/strict';
import { test } from 'node:test';
import { rosHttpUrl, rosReachable } from '../src/Services/ros/rosProbe.ts';

const ORIGIN = 'https://lucy.local:4004';

function stubFetch(result: Response | Error): string[] {
    const calls: string[] = [];
    globalThis.fetch = (async (input: string) => {
        calls.push(input);
        if (result instanceof Error) throw result;
        return result;
    }) as typeof fetch;
    return calls;
}

test('websocket urls are probed over http', () => {
    assert.equal(rosHttpUrl('wss://lucy.local:4004/api/ros'), 'https://lucy.local:4004/api/ros');
    assert.equal(rosHttpUrl('ws://10.0.0.2:9180/ros'), 'http://10.0.0.2:9180/ros');
});

test('the bridge refusing a plain GET means it is up', async () => {
    const calls = stubFetch(new Response('', { status: 400 }));
    assert.equal(await rosReachable('wss://lucy.local:4004/api/ros', ORIGIN), true);
    assert.deepEqual(calls, ['https://lucy.local:4004/api/ros']);
});

test('a proxy error means the bridge is not up yet', async () => {
    stubFetch(new Response('', { status: 500 }));
    assert.equal(await rosReachable('wss://lucy.local:4004/api/ros', ORIGIN), false);
});

test('an unreachable host means the bridge is not up yet', async () => {
    stubFetch(new TypeError('NetworkError'));
    assert.equal(await rosReachable('ws://10.0.0.2:9180/ros', ORIGIN), false);
});

test('a server without the bridge route is not a bridge', async () => {
    stubFetch(new Response('', { status: 404 }));
    assert.equal(await rosReachable('wss://lucy.local:4004/api/ros', ORIGIN), false);
});
