import { test } from 'node:test';
import assert from 'node:assert/strict';
import { followUpdate, runningUpdate, updateModules, type RunningChange } from '../src/Services/lucyd/updateModules.ts';
import type { LucydClient } from '../src/Services/lucyd/client.ts';
import type { ActiveState, Command, ModuleInfo } from '../src/Services/lucyd/types.ts';

const ignore = () => undefined;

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
    assert.deepEqual(await updateModules(client, { add: ['sensors', 'random'], remove: ['poses'] }, ignore, 0), []);
    assert.deepEqual(started, ['lucy.remove@poses poses', 'lucy.add@sensors sensors', 'lucy.add@random random']);
});

test('the update goes on when the panel restarts with its new addon', async () => {
    const { client } = lucyd({ 'lucy.add@sensors': ['active', 'dropped', 'dropped', 'inactive'] });
    assert.deepEqual(await updateModules(client, { add: ['sensors'], remove: [] }, ignore, 0), []);
});

test('the first failure stops the update and tells what the command printed', async () => {
    const { client, started } = lucyd({ 'lucy.add@gazebo': ['failed'], 'lucy.add@mujoco': ['inactive'] },
        ['lucyd: starting `lucy.add@gazebo`', 'no internet', 'lucyd: exited with code 1']);
    assert.deepEqual(await updateModules(client, { add: ['gazebo', 'mujoco'], remove: [] }, ignore, 0), ['lucy add gazebo failed', 'no internet']);
    assert.deepEqual(started, ['lucy.add@gazebo gazebo']);
});

test('a change lucyd refuses is an error, not an endless wait', async () => {
    const { client } = lucyd({});
    await assert.rejects(updateModules(client, { add: ['gazebo'], remove: [] }, ignore, 0), /not allowed/);
});

const report = (...steps: object[]) => `progress: ${JSON.stringify({ total: 2, steps, errors: [] })}`;

test('each poll shows the last report of this run, and none of an earlier one', async () => {
    const step = { label: 'Building', status: 'run', fraction: 0.5, count: '1/2', lines: ['[1/2] a'] };
    const { client } = lucyd({ 'lucy.add@poses': ['active', 'inactive'] },
        [report({ ...step, label: 'Old' }), 'lucyd: starting `lucy.add@poses`', report(), report(step)]);
    const shown: RunningChange[] = [];
    assert.deepEqual(await followUpdate(client, 'lucy.add@poses', (change) => shown.push(change), 0), []);
    assert.deepEqual(shown[0], { action: 'add', id: 'poses', progress: null });
    assert.deepEqual(shown.at(-1)!.progress, { total: 2, steps: [step], errors: [] });
});

test('the last report is kept once it has left the log, but not when the unit starts again', async () => {
    const start = 'lucyd: starting `lucy.add@poses`';
    const logs = [[start, report()], ['no report any more'], [report(), 'lucyd: killed by a signal', start]];
    const request = async () => ({ kind: 'unit', unit: { summary: { state: logs.length > 1 ? 'active' : 'inactive' }, logs: logs.shift() } });
    const shown: RunningChange[] = [];
    await followUpdate({ request } as unknown as LucydClient, 'lucy.add@poses', (change) => shown.push(change), 0);
    assert.deepEqual(shown.slice(1).map(({ progress }) => progress !== null), [true, true, false]);
});

test('a failure names the step that failed, and leaves the reports out of what was printed', async () => {
    const { client } = lucyd({ 'lucy.add@poses': ['failed'] },
        ['no space left', report({ label: 'Installing packages', status: 'fail', fraction: null, count: '', lines: [] })]);
    assert.deepEqual(await followUpdate(client, 'lucy.add@poses', ignore, 0), ['Installing packages failed', 'no space left']);
});

test('the lines that tell the error come instead of the last ones', async () => {
    const step = { label: 'Building', status: 'fail', fraction: 0, count: '', lines: [] };
    const { client } = lucyd({ 'lucy.add@poses': ['failed'] },
        [`progress: ${JSON.stringify({ total: 1, steps: [step], errors: ['main.tsx:33: ERROR'] })}`, 'at Socket.emit']);
    assert.deepEqual(await followUpdate(client, 'lucy.add@poses', ignore, 0), ['Building failed', 'main.tsx:33: ERROR']);
});

test('only a live module change counts as a running update', () => {
    const units = (state: ActiveState) => [{ units: [
        { name: 'lucy.add@', state: 'inactive' }, { name: 'lucy.emulator@so_arm101_urdf', state: 'active' }, { name: 'lucy.remove@poses', state },
    ] }] as unknown as ModuleInfo[];
    assert.equal(runningUpdate(units('active')), 'lucy.remove@poses');
    assert.equal(runningUpdate(units('inactive')), undefined);
});
