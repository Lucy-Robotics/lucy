import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { useModuleUpdate } from '../src/hooks/useModuleUpdate.ts';
import type { ModuleUpdate } from '../src/hooks/useModuleUpdate.ts';
import type { LucydClient } from '../src/Services/lucyd/client.ts';
import type { Command, ModuleInfo } from '../src/Services/lucyd/types.ts';

test('an update is done only when it made every change, and a refused one can be tried again', async () => {
    let refusal: string | null = '`lucy.add@poses` is not allowed';
    const request = async ({ cmd }: Command) => {
        if (cmd === 'start' && refusal) throw refusal;
        return { kind: 'unit', unit: { summary: { state: 'inactive' }, logs: [] } };
    };
    const client = { request, getStatus: () => 'connected' } as unknown as LucydClient;
    let current!: ModuleUpdate;
    const view = await render(React.createElement(function Probe() {
        current = useModuleUpdate(client, []);
        return null;
    }));
    const update = async () => {
        await act(async () => { void current.update({ add: ['poses'], remove: [] }); });
        assert.ok(await waitFor(() => !current.isUpdating));
        return [current.isDone, current.problem];
    };
    assert.deepEqual(await update(), [false, [refusal]]);
    refusal = null;
    assert.deepEqual(await update(), [true, []]);
    await view.unmount();
});

test('an update that runs when the page loads is shown until it ends', async () => {
    let state = 'active';
    const request = async () => ({ kind: 'unit', unit: { summary: { state }, logs: [] } });
    const client = { request, getStatus: () => 'connected' } as unknown as LucydClient;
    const modules = [{ units: [{ name: 'lucy.add@poses', state: 'active' }] }] as unknown as ModuleInfo[];
    let current!: ModuleUpdate;
    const view = await render(React.createElement(function Probe() {
        current = useModuleUpdate(client, modules);
        return null;
    }));
    assert.ok(await waitFor(() => current.running?.id === 'poses'));
    state = 'inactive';
    assert.ok(await waitFor(() => current.isDone && !current.isUpdating && current.running === null));
    await view.unmount();
});
