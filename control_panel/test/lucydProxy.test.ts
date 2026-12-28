import { test } from 'node:test';
import assert from 'node:assert/strict';
import { guardLucydRelay, isLoopbackAddress, lucydLoopbackOnly, lucydWsTarget, robotApiTarget } from '../vite.config.ts';

const throwingReader = () => { throw new Error('ENOENT'); };

test('the lucyd proxy target comes from .lucy/run/lucyd.ws when lucyd runs', () => {
  const target = lucydWsTarget({}, () => '127.0.0.1:45678\n');
  assert.equal(target, 'ws://127.0.0.1:45678');
  assert.equal(lucydWsTarget({}, () => '[::1]:7421'), 'ws://[::1]:7421');
});

test('the lucyd proxy target falls back to PORT_LUCYD then to 7421', () => {
  assert.equal(lucydWsTarget({ PORT_LUCYD: '9999' }, throwingReader), 'ws://127.0.0.1:9999');
  assert.equal(lucydWsTarget({}, throwingReader), 'ws://127.0.0.1:7421');
  assert.equal(lucydWsTarget({}, () => '  \n'), 'ws://127.0.0.1:7421');
});

test('the api proxy follows the robot lucyd runs, else the default port', () => {
  const running = JSON.stringify([
    { instance: 'arm', units: [], port_of: { 'core.zenohd@arm': 21000, 'core.api@arm': 21001 } },
  ]);
  assert.equal(robotApiTarget('9180', () => running).port, '21001');
  assert.equal(robotApiTarget('9180', () => '[]').port, '9180');
  assert.equal(robotApiTarget('9180', () => '{').port, '9180');
  assert.equal(robotApiTarget('9180', throwingReader).port, '9180');
});

test('the dev server proxies ^/lucyd as a websocket and strips the prefix', async () => {
  const { default: defineConfig } = await import('../vite.config.ts');
  const resolved = typeof defineConfig === 'function' ? defineConfig({ mode: 'development', command: 'serve' }) : defineConfig;
  const proxy = (await resolved).server?.proxy as Record<string, { ws?: boolean; rewrite?: (path: string) => string }>;
  const lucyd = proxy['^/lucyd'];
  assert.ok(lucyd, 'the ^/lucyd proxy exists');
  assert.equal(lucyd.ws, true);
  assert.equal(lucyd.rewrite!('/lucyd'), '');
  assert.equal(lucyd.rewrite!('/lucyd/'), '/');
  assert.equal(proxy['^/api/'].ws, true);
});

test('only loopback peers count as local', () => {
  for (const ok of ['127.0.0.1', '127.1.2.3', '::1', '::ffff:127.0.0.1']) assert.ok(isLoopbackAddress(ok), ok);
  for (const bad of [undefined, '', '192.168.1.5', '10.0.0.1', '::ffff:192.168.1.5', '2001:db8::1', '127.0.0.1.evil', '1127.0.0.1']) {
    assert.ok(!isLoopbackAddress(bad), String(bad));
  }
});

type Handler = (...args: any[]) => void; // eslint-disable-line @typescript-eslint/no-explicit-any

function fakeServer(guard: (server: Parameters<typeof guardLucydRelay>[0]) => void = guardLucydRelay) {
  const log: string[] = [];
  let middleware: Handler = () => {};
  let upgrade: Handler = () => {};
  guard({
    middlewares: { use: (h) => { middleware = h; log.push('middleware'); } },
    httpServer: { prependListener: (_event, l) => { upgrade = l; log.push('upgrade'); } },
  });
  return { log, middleware: (...a: unknown[]) => middleware(...a), upgrade: (...a: unknown[]) => upgrade(...a) };
}
const peer = (remoteAddress: string, url = '/lucyd', headers: Record<string, string> = {}) =>
  ({ url, socket: { remoteAddress }, headers: { host: 'localhost:4004', ...headers } });

test('the relay guard registers a middleware and a prepended upgrade listener', () => {
  assert.deepEqual(fakeServer().log, ['middleware', 'upgrade']);
});

test('the lucyd relay answers 403 to a remote HTTP peer and lets loopback and other paths through', () => {
  const server = fakeServer();
  let next = 0;
  const res = { statusCode: 200, body: '', end(b?: string) { this.body = b ?? ''; } };
  server.middleware(peer('192.168.1.5'), res, () => next++);
  assert.equal(res.statusCode, 403);
  assert.equal(next, 0);
  server.middleware(peer('127.0.0.1'), res, () => next++);
  server.middleware(peer('::1'), res, () => next++);
  server.middleware(peer('192.168.1.5', '/api/ros'), res, () => next++);
  assert.equal(next, 3);
});

test('the lucyd relay destroys the socket of a remote WebSocket upgrade only', () => {
  const server = fakeServer();
  const calls: string[] = [];
  const socket = { destroy: () => calls.push('socket') };
  const remote = peer('10.0.0.7');
  server.upgrade(remote, socket);
  assert.deepEqual(calls, ['socket']);
  // Vite's proxy upgrade listener still runs after ours: its ^/lucyd match must fail.
  assert.equal(remote.url, '/__lucyd_forbidden');
  assert.ok(!/^\/lucyd/.test(remote.url));
  const local = peer('::ffff:127.0.0.1');
  server.upgrade(local, socket);
  const other = peer('10.0.0.7', '/api/ros');
  server.upgrade(other, socket);
  assert.deepEqual(calls, ['socket']);
  assert.equal(local.url, '/lucyd');
  assert.equal(other.url, '/api/ros');
});

test('the preview server guards the relay like the dev server', () => {
  const { configureServer, configurePreviewServer } = lucydLoopbackOnly();
  for (const hook of [configureServer, configurePreviewServer]) {
    assert.deepEqual(fakeServer(hook).log, ['middleware', 'upgrade']);
  }
});

test('the lucyd relay refuses what a reverse proxy on this machine forwards', () => {
  const server = fakeServer();
  const destroyed = (headers: Record<string, string>) => {
    let count = 0;
    server.upgrade(peer('127.0.0.1', '/lucyd', headers), { destroy: () => count++ });
    return count === 1;
  };
  assert.ok(destroyed({ host: 'demo.example.com' }));
  assert.ok(destroyed({ host: 'demo.example.com', origin: 'http://localhost' }));
  assert.ok(destroyed({ host: 'localhost.example.com' }));
  assert.ok(destroyed({ 'x-forwarded-for': '203.0.113.9' }));
  for (const host of ['localhost', 'localhost:4004', '127.0.0.1:4004', '[::1]:4004']) assert.ok(!destroyed({ host }), host);
});

test('the page gets the id, name, type and description of every catalog module', async () => {
  const { catalogModules } = await import('../vite.config.ts');
  const text = JSON.stringify({ modules: [
    { id: 'emulator', name: 'emulator', module_type: 'backend', description: 'No hardware.', path: 'modules/backends/emulator' },
    { id: 'marty_urdf', name: 'Marty', module_type: 'robot', description: 'Marty.', requires: ['core'] },
  ] });
  assert.deepEqual(catalogModules(text), [
    { id: 'emulator', name: 'emulator', module_type: 'backend', description: 'No hardware.' },
    { id: 'marty_urdf', name: 'Marty', module_type: 'robot', description: 'Marty.' },
  ]);
  const mine = { id: 'my_arm', name: 'My Arm', module_type: 'robot', description: '' };
  assert.deepEqual(catalogModules(text, JSON.stringify({ modules: ['my_arm'], user: [{ ...mine, user: true }] })).at(-1), mine);
});
