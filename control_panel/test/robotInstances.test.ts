import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
    fetchInstances,
    robotModules,
    robotTemplates,
    rosbridgePort,
    rosbridgeWsUrl,
    startRobot,
    stopRobot,
} from '../src/Services/lucyd/instances.ts';
import type { LucydClient } from '../src/Services/lucyd/client.ts';
import type { Command, InstanceInfo, ModuleInfo, Reply } from '../src/Services/lucyd/types.ts';

/** Minimal stand-in for LucydClient: records commands, answers with scripted replies. */
function fakeClient(replies: Reply[]): { client: LucydClient; sent: Command[] } {
    const sent: Command[] = [];
    const queue = [...replies];
    const client = {
        request(command: Command): Promise<Reply> {
            sent.push(command);
            const reply = queue.shift();
            if (!reply) return Promise.reject(new Error('no scripted reply'));
            return Promise.resolve(reply);
        },
    } as unknown as LucydClient;
    return { client, sent };
}

const modules: ModuleInfo[] = [
    {
        id: 'emulator',
        module_type: 'backend',
        path: 'modules/backends/emulator',
        units: [
            { name: 'emulator.robot@', module: 'emulator', kind: 'target', state: 'inactive', template: true },
            { name: 'emulator.control@', module: 'emulator', kind: 'service', state: 'inactive', template: true },
        ],
    },
    {
        id: 'core',
        module_type: 'core',
        path: 'modules/core',
        units: [{ name: 'core.rosbridge', module: 'core', kind: 'service', state: 'inactive', template: false }],
    },
    { id: 'so_arm101_urdf', module_type: 'robot', path: 'modules/robots/so_arm101_urdf', units: [] },
    { id: 'inmoov_urdf', module_type: 'robot', path: 'modules/robots/inmoov_urdf', units: [] },
];

const instances: InstanceInfo[] = [
    {
        instance: 'arm',
        arg: 'so_arm101_urdf',
        ports: [
            { unit: 'core.zenohd@arm', port: 21000 },
            { unit: 'core.rosbridge@arm', port: 21001 },
        ],
    },
    { instance: 'leg', ports: [{ unit: 'core.rosbridge@leg', port: 21002 }] },
];

test('robotTemplates finds only the .robot@ templates', () => {
    assert.deepEqual(robotTemplates(modules), [{ module: 'emulator', template: 'emulator.robot@' }]);
});

test('robotModules lists robot-typed modules sorted', () => {
    assert.deepEqual(robotModules(modules), ['inmoov_urdf', 'so_arm101_urdf']);
});

test('rosbridgePort picks the rosbridge unit port of the instance', () => {
    assert.equal(rosbridgePort(instances, 'arm'), 21001);
    assert.equal(rosbridgePort(instances, 'leg'), 21002);
    assert.equal(rosbridgePort(instances, 'missing'), undefined);
});

test('rosbridgeWsUrl targets the panel host by default', () => {
    assert.equal(rosbridgeWsUrl(21001), 'ws://127.0.0.1:21001');
    assert.equal(rosbridgeWsUrl(21001, 'robot.local'), 'ws://robot.local:21001');
});

test('fetchInstances sends the instances command and unwraps the reply', async () => {
    const { client, sent } = fakeClient([{ kind: 'instances', instances }]);
    const got = await fetchInstances(client);
    assert.deepEqual(sent, [{ cmd: 'instances' }]);
    assert.equal(got.length, 2);
    assert.equal(got[0].instance, 'arm');
});

test('startRobot sends start with unit and arg', async () => {
    const { client, sent } = fakeClient([{ kind: 'done' }]);
    await startRobot(client, 'emulator.robot@', 'arm', 'so_arm101_urdf');
    assert.deepEqual(sent, [
        { cmd: 'start', unit: 'emulator.robot@arm', arg: 'so_arm101_urdf' },
    ]);
});

test('stopRobot sends stop for the instance target', async () => {
    const { client, sent } = fakeClient([{ kind: 'done' }]);
    await stopRobot(client, 'emulator.robot@', 'arm');
    assert.deepEqual(sent, [{ cmd: 'stop', unit: 'emulator.robot@arm' }]);
});
