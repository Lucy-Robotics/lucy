import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import http from 'node:http';
import type { AddressInfo } from 'node:net';
import os from 'node:os';
import path from 'node:path';
import type { ViteDevServer } from 'vite';
import { panelHost, servedOn } from '../panelHost.ts';

test('the saved address wins over LUCY_PANEL_HOST, and this device is the default', () => {
    const dir = mkdtempSync(path.join(os.tmpdir(), 'lucy-host-'));
    assert.equal(panelHost({ LUCY_DATA_DIR: dir }), '127.0.0.1');
    assert.equal(panelHost({ LUCY_DATA_DIR: dir, LUCY_PANEL_HOST: '0.0.0.0' }), '0.0.0.0');
    writeFileSync(path.join(dir, 'panel_host'), '127.0.0.1');
    assert.equal(panelHost({ LUCY_DATA_DIR: dir, LUCY_PANEL_HOST: '0.0.0.0' }), '127.0.0.1');
    writeFileSync(path.join(dir, 'panel_host'), '');
    assert.throws(() => panelHost({ LUCY_DATA_DIR: dir, LUCY_PANEL_HOST: 'robot' }), /not an IPv4 address/);
    rmSync(dir, { recursive: true });
});

const lan = Object.values(os.networkInterfaces()).flat().find((each) => each?.family === 'IPv4' && !each.internal)?.address;

test('a network address is served next to this device', { skip: !lan }, async () => {
    const { host, plugin } = servedOn(lan as string);
    assert.equal(host, '127.0.0.1');
    const httpServer = http.createServer((request, reply) => reply.end(request.socket.localAddress));
    (plugin.configureServer as (server: ViteDevServer) => void)({ httpServer } as unknown as ViteDevServer);
    await new Promise<void>((done) => httpServer.listen(0, host, done));
    const { port } = httpServer.address() as AddressInfo;
    for (const address of [host, lan]) {
        const reply = await fetch(`http://${address}:${port}/`, { headers: { connection: 'close' } });
        assert.equal(await reply.text(), address);
    }
    httpServer.closeAllConnections();
    await new Promise((done) => httpServer.close(done));
});
