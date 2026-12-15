import { test } from 'node:test';
import assert from 'node:assert/strict';
import { lucydWsTarget } from '../vite.config.ts';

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

test('the dev server proxies ^/lucyd as a websocket and strips the prefix', async () => {
  const { default: defineConfig } = await import('../vite.config.ts');
  const resolved = typeof defineConfig === 'function' ? defineConfig({ mode: 'development', command: 'serve' }) : defineConfig;
  const proxy = (await resolved).server?.proxy as Record<string, { ws?: boolean; rewrite?: (path: string) => string }>;
  const lucyd = proxy['^/lucyd'];
  assert.ok(lucyd, 'the ^/lucyd proxy exists');
  assert.equal(lucyd.ws, true);
  assert.equal(lucyd.rewrite!('/lucyd'), '');
  assert.equal(lucyd.rewrite!('/lucyd/'), '/');
  // /rosbridge is untouched.
  assert.equal(proxy['^/rosbridge'].ws, true);
});
