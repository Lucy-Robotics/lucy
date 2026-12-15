/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './react-harness.ts';
import assert from 'node:assert/strict';
import { test, type TestContext } from 'node:test';
import { isConnectionCancelled, RosBridgeService, getDefaultRosUrl, ROS_URL_KEY } from '../src/Services/ros/ros.service.ts';

const A = 'ws://localhost:21001';
const B = 'ws://localhost:22001';

type Internals = { createConnection: () => unknown; url: string };

const httpOf = (wsUrl: string) => wsUrl.replace(/^ws/, 'http');

/**
 * Probes answer when the test says so (or never, for `down` URLs); dialled URLs are
 * recorded. `autoConnect` dials succeed unless `hold` is set. Everything is restored
 * after the test.
 */
function setup(t: TestContext, options: { down?: string[]; hold?: boolean } = {}) {
    const realFetch = globalThis.fetch;
    const bridge = RosBridgeService.getInstance();
    const internals = bridge as unknown as Internals;
    const realCreate = internals.createConnection;
    const pending = new Map<string, () => void>();
    const down = new Set((options.down ?? []).map(httpOf));
    globalThis.fetch = ((input: string) => {
        const url = String(input);
        if (down.has(url)) return Promise.resolve(new Response('', { status: 502 }));
        return new Promise<Response>((resolve) => {
            pending.set(url, () => resolve(new Response('', { status: 400 })));
        });
    }) as typeof fetch;
    const dialled: string[] = [];
    internals.createConnection = () => {
        dialled.push(internals.url);
        const handlers: Record<string, (() => void)[]> = {};
        if (!options.hold) setTimeout(() => handlers.connection?.forEach((h) => h()), 0);
        return {
            on(event: string, handler: () => void) { (handlers[event] ??= []).push(handler); },
            off() {},
            close() {},
        };
    };
    localStorage.removeItem(ROS_URL_KEY);
    bridge.disconnect();
    t.after(() => {
        bridge.disconnect();
        globalThis.fetch = realFetch;
        internals.createConnection = realCreate;
    });
    const release = (wsUrl: string) => pending.get(httpOf(wsUrl))?.();
    const tick = () => new Promise((resolve) => setTimeout(resolve, 0));
    return { bridge, dialled, release, tick };
}

test('a connect still probing is cancelled when the panel moves to another instance', async (t) => {
    const { bridge, dialled, release, tick } = setup(t);
    const a = bridge.connect(A, { persist: false });
    const aOutcome = a.then(() => 'connected', (err: unknown) => err);
    bridge.disconnect();
    const b = bridge.connect(B, { persist: false });
    release(B);
    await tick();
    release(A);
    assert.ok(isConnectionCancelled(await aOutcome));
    await b;
    assert.deepEqual(dialled, [B]);
});

test('disconnect() rejects a connect that is already dialling', async (t) => {
    const { bridge, dialled, release, tick } = setup(t, { hold: true });
    const a = bridge.connect(A, { persist: false });
    const outcome = a.then(() => 'connected', (err: unknown) => err);
    release(A);
    await tick();
    assert.deepEqual(dialled, [A]);
    bridge.disconnect();
    assert.ok(isConnectionCancelled(await outcome));
});

test('a second connect to the URL being probed joins it', async (t) => {
    const { bridge, dialled, release } = setup(t);
    const first = bridge.connect(B, { persist: false });
    const second = bridge.connect(B);
    release(B);
    await Promise.all([first, second]);
    assert.deepEqual(dialled, [B]);
});

test('an auto-connect tick during the probe of B does not bring A back', async (t) => {
    const { bridge, dialled, release, tick } = setup(t);
    // The panel was on A, the hook cleanup disconnected it.
    const first = bridge.connect(A, { persist: false });
    release(A);
    await first;
    bridge.disconnect();
    const b = bridge.connect(B, { persist: false });
    // AppHeader: connect(currentUrl) while the status is still disconnected.
    const autoConnect = bridge.connect(bridge.currentUrl, { persist: false });
    assert.equal(bridge.currentUrl, B);
    release(B);
    await tick();
    await Promise.all([b, autoConnect]);
    assert.deepEqual(dialled, [A, B]);
});

test('going back to a default rosbridge that is down does not re-dial A', async (t) => {
    const def = getDefaultRosUrl();
    const { bridge, dialled, release } = setup(t, { down: [def] });
    const first = bridge.connect(A, { persist: false });
    // A answers once; later probes of the default are refused.
    release(A);
    await first;
    bridge.disconnect();
    await bridge.connect(def, { persist: false }).catch(() => undefined);
    await bridge.connect(bridge.currentUrl, { persist: false }).catch(() => undefined);
    assert.equal(bridge.currentUrl, def);
    // Only the first, real connection to A: the retry on the default must not re-dial A.
    assert.deepEqual(dialled, [A]);
});

test('an auto-connect call made with the live currentUrl during B probe joins B', async (t) => {
    const { bridge, dialled, release, tick } = setup(t);
    const first = bridge.connect(A, { persist: false });
    release(A);
    await first;
    bridge.disconnect();
    const b = bridge.connect(B, { persist: false });
    // The tick reads the live URL (B), not the URL of AppHeader's last render (A).
    const tickCall = bridge.connect(bridge.currentUrl, { persist: false });
    release(B);
    await tick();
    await Promise.all([b, tickCall]);
    assert.equal(bridge.currentUrl, B);
    assert.deepEqual(dialled, [A, B]);
});

test('persist is per caller: a persist:false joiner never writes, a persist:true joiner writes after success', async (t) => {
    const { bridge, release, tick } = setup(t);
    localStorage.removeItem(ROS_URL_KEY);
    t.after(() => localStorage.removeItem(ROS_URL_KEY));
    const first = bridge.connect(B, { persist: false });
    const joiner = bridge.connect(B, { persist: false });
    release(B);
    await Promise.all([first, joiner]);
    assert.equal(localStorage.getItem(ROS_URL_KEY), null);

    bridge.disconnect();
    const probe = bridge.connect(A, { persist: false });
    const persisting = bridge.connect(A);
    assert.equal(localStorage.getItem(ROS_URL_KEY), null);
    release(A);
    await tick();
    await Promise.all([probe, persisting]);
    assert.equal(localStorage.getItem(ROS_URL_KEY), A);
});

test('a persist:true caller that starts the probe still writes, and a persist:false joiner does not undo it', async (t) => {
    const { bridge, release } = setup(t);
    localStorage.removeItem(ROS_URL_KEY);
    t.after(() => localStorage.removeItem(ROS_URL_KEY));
    const first = bridge.connect(B);
    const joiner = bridge.connect(B, { persist: false });
    release(B);
    await Promise.all([first, joiner]);
    assert.equal(localStorage.getItem(ROS_URL_KEY), B);
});
