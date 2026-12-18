import { renderHook } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fakeRosBridge } from './fakeRosBridge.ts';
import { useRosConnection } from '../src/hooks/useRosConnection.hook.ts';

test('a hook mounted while connected reports connected from its first render', async () => {
    const ros = fakeRosBridge();
    await ros.setConnection('connected');
    const seen: string[] = [];

    const view = await renderHook(() => {
        const { connectionStatus } = useRosConnection();
        seen.push(connectionStatus);
    }, undefined);

    assert.equal(seen[0], 'connected');
    await view.unmount();
    await ros.setConnection('disconnected');
});
