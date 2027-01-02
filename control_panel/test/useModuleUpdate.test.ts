import { act, render, wait, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { useModuleUpdate } from '../src/hooks/useModuleUpdate.ts';
import type { ModuleUpdate } from '../src/hooks/useModuleUpdate.ts';
import type { LucydClient } from '../src/Services/lucyd/client.ts';
import type { Command, ModuleInfo } from '../src/Services/lucyd/types.ts';

test('an update is done only when it made every change, and a refused one can be tried again', async () => {
    let refusal: string | null = '`lucy.change@poses` is not allowed';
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
    const modules = [{ units: [{ name: 'lucy.change@poses', state: 'active' }] }] as unknown as ModuleInfo[];
    let current!: ModuleUpdate;
    const view = await render(React.createElement(function Probe() {
        current = useModuleUpdate(client, modules);
        return null;
    }));
    assert.ok(await waitFor(() => current.running?.add[0] === 'poses'));
    state = 'inactive';
    assert.ok(await waitFor(() => current.isDone && !current.isUpdating && current.running === null));
    await view.unmount();
});

test('the next change another page starts is shown too, even before the end of the first one is known', async () => {
    const states: Record<string, string> = { 'lucy.change@-a': 'active', 'lucy.change@b': 'inactive' };
    const request = async ({ unit }: { unit: string }) => ({ kind: 'unit', unit: { summary: { state: states[unit] }, logs: [] } });
    const client = { request, getStatus: () => 'connected' } as unknown as LucydClient;
    let current!: ModuleUpdate;
    let refresh!: () => void;
    const list = () => [{ units: Object.entries(states).map(([name, state]) => ({ name, state })) }] as unknown as ModuleInfo[];
    const view = await render(React.createElement(function Probe() {
        const [modules, setModules] = React.useState(list);
        refresh = () => setModules(list());
        current = useModuleUpdate(client, modules);
        return null;
    }));
    assert.ok(await waitFor(() => current.running?.remove[0] === 'a'));
    Object.assign(states, { 'lucy.change@-a': 'inactive', 'lucy.change@b': 'active' });
    await act(async () => refresh());
    assert.ok(await waitFor(() => current.isUpdating && current.running?.add[0] === 'b'));
    states['lucy.change@b'] = 'inactive';
    await act(async () => refresh());
    assert.ok(await waitFor(() => current.isDone && !current.isUpdating));
    await view.unmount();
});

for (const end of ['inactive', 'failed']) {
    test(`a visitor of the public website follows the update of the owner until it is ${end}, without an error of its own`, async () => {
        const request = async () => { throw '`get` is not allowed on this transport'; };
        const client = { request, getStatus: () => 'connected' } as unknown as LucydClient;
        const list = (state: string) => [{ units: [{ name: 'lucy.change@poses', state }] }] as unknown as ModuleInfo[];
        const seen: ModuleUpdate[] = [];
        let setState!: (state: string) => void;
        const view = await render(React.createElement(function Probe() {
            const [modules, setModules] = React.useState(() => list('active'));
            setState = (state) => setModules(list(state));
            seen.push(useModuleUpdate(client, modules));
            return null;
        }));
        await act(() => wait(1500));
        assert.deepEqual(seen.at(-1)!.running, { add: ['poses'], remove: [], progress: null });
        assert.ok(seen.every(({ problem }) => problem.length === 0));
        await act(async () => setState(end));
        assert.ok(await waitFor(() => !seen.at(-1)!.isUpdating));
        assert.deepEqual(seen.at(-1)!.problem, end === 'failed' ? ['lucy add poses failed'] : []);
        await view.unmount();
    });
}

test('the owner who reloads the page during an update still sees why it failed', async () => {
    const request = async () => ({ kind: 'unit', unit: { summary: { state: 'failed' }, logs: ['no internet'] } });
    const client = { request, getStatus: () => 'connected' } as unknown as LucydClient;
    const modules = [{ units: [{ name: 'lucy.change@poses', state: 'active' }] }] as unknown as ModuleInfo[];
    let current!: ModuleUpdate;
    const view = await render(React.createElement(function Probe() {
        current = useModuleUpdate(client, modules);
        return null;
    }));
    assert.ok(await waitFor(() => current.problem.length > 0));
    assert.deepEqual(current.problem, ['lucy add poses failed', 'no internet']);
    await view.unmount();
});

test('an update can be stopped only while it installs packages, which leaves Lucy as it was', async () => {
    const sent: Command[] = [];
    let status = 'run';
    let state = 'active';
    const report = () => `progress: ${JSON.stringify({ steps: [{ label: 'Installing packages', status, fraction: 0, count: '', lines: [] }], errors: [] })}`;
    const request = async (command: Command) => {
        sent.push(command);
        return { kind: 'unit', unit: { summary: { state }, logs: [report()] } };
    };
    const client = { request, getStatus: () => 'connected' } as unknown as LucydClient;
    const modules = [{ units: [{ name: 'lucy.change@gazebo', state: 'active' }] }] as unknown as ModuleInfo[];
    let current!: ModuleUpdate;
    const view = await render(React.createElement(function Probe() {
        current = useModuleUpdate(client, modules);
        return null;
    }));
    assert.ok(await waitFor(() => !!current.stop));
    await act(async () => current.stop!());
    assert.deepEqual(sent.filter(({ cmd }) => cmd === 'stop'), [{ cmd: 'stop', unit: 'lucy.change@gazebo' }]);
    status = 'ok';
    assert.ok(await waitFor(() => current.isUpdating && !current.stop));
    state = 'inactive';
    assert.ok(await waitFor(() => !current.isUpdating));
    await view.unmount();
});
