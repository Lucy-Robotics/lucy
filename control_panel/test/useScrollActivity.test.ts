import { test } from 'node:test';
import assert from 'node:assert/strict';
import { act, renderHook, wait } from './react-harness.ts';
import { useScrollActivity } from '../src/Components/useScrollActivity.ts';

test('the scroll is active after a ping and idle again once it stops', async () => {
    const view = await renderHook(({ ms }) => useScrollActivity(ms), { ms: 40 });
    assert.equal(view.result.current.active, false);
    await act(async () => view.result.current.ping());
    assert.equal(view.result.current.active, true);
    await act(async () => {
        await wait(80);
    });
    assert.equal(view.result.current.active, false);
    await view.unmount();
});

test('pings during a scroll keep it active until the last one expires', async () => {
    const view = await renderHook(({ ms }) => useScrollActivity(ms), { ms: 60 });
    await act(async () => view.result.current.ping());
    await act(async () => {
        await wait(40);
        view.result.current.ping();
        await wait(40);
    });
    assert.equal(view.result.current.active, true);
    await act(async () => {
        await wait(90);
    });
    assert.equal(view.result.current.active, false);
    await view.unmount();
});
