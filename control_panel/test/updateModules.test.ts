import { test } from 'node:test';
import assert from 'node:assert/strict';
import { updateModules } from '../src/Services/lucyd/updateModules.ts';
import type { LucydClient } from '../src/Services/lucyd/client.ts';
import type { ActiveState, Command } from '../src/Services/lucyd/types.ts';

/** Each `get` of a unit gives its next state, the last one again and again; 'dropped' loses the connection. */
function lucyd(states: Record<string, (ActiveState | 'dropped')[]>, logs: string[] = []) {
    const started: string[] = [];
    let status = 'connected';
    const request = async (command: Command) => {
        if (command.cmd === 'start') {
            if (!states[command.unit]) throw `\`${command.unit}\` is not allowed`;
            started.push(`${command.unit} ${command.args}`);
            return { kind: 'started', unit: command.unit };
        }
        const { unit } = command as { unit: string };
        const state = states[unit].length > 1 ? states[unit].shift()! : states[unit][0];
        status = state === 'dropped' ? 'unreachable' : 'connected';
        if (state === 'dropped') throw 'lucyd connection closed';
        return { kind: 'unit', unit: { summary: { name: unit, state }, logs } };
    };
    return { started, client: { request, getStatus: () => status } as unknown as LucydClient };
}

test('modules are removed then added, each once the previous one is done', async () => {
    const { client, started } = lucyd({
        'lucy.remove@poses': ['active', 'inactive'],
        'lucy.add@sensors': ['activating', 'active', 'inactive'],
        'lucy.add@random': ['inactive'],
    });
    assert.deepEqual(await updateModules(client, { add: ['sensors', 'random'], remove: ['poses'] }, 0), []);
    assert.deepEqual(started, ['lucy.remove@poses poses', 'lucy.add@sensors sensors', 'lucy.add@random random']);
});

test('the update goes on when the panel restarts with its new addon', async () => {
    const { client } = lucyd({ 'lucy.add@sensors': ['active', 'dropped', 'dropped', 'inactive'] });
    assert.deepEqual(await updateModules(client, { add: ['sensors'], remove: [] }, 0), []);
});

test('the first failure stops the update and tells what the command printed', async () => {
    const { client, started } = lucyd({ 'lucy.add@gazebo': ['failed'], 'lucy.add@mujoco': ['inactive'] },
        ['lucyd: starting `lucy.add@gazebo`', 'no internet', 'lucyd: exited with code 1']);
    assert.deepEqual(await updateModules(client, { add: ['gazebo', 'mujoco'], remove: [] }, 0), ['no internet']);
    assert.deepEqual(started, ['lucy.add@gazebo gazebo']);
});

test('a change lucyd refuses is an error, not an endless wait', async () => {
    const { client } = lucyd({});
    await assert.rejects(updateModules(client, { add: ['gazebo'], remove: [] }, 0), /not allowed/);
});
