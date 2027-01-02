import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
    fetchInstances,
    instanceStack,
    robotModules,
    robotTemplateOf,
    robotTemplates,
    apiPort,
    apiWsUrl,
    startRobot,
    stopRobot,
} from '../src/Services/lucyd/instances.ts';
import type { LucydClient } from '../src/Services/lucyd/client.ts';
import type { ActiveState, Command, InstanceInfo, ModuleInfo, Reply, UnitSummary } from '../src/Services/lucyd/types.ts';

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
        units: [{ name: 'core.api', module: 'core', kind: 'service', state: 'inactive', template: false }],
    },
    { id: 'so_arm101_urdf', module_type: 'robot', path: 'modules/robots/so_arm101_urdf', units: [] },
    { id: 'inmoov_urdf', module_type: 'robot', path: 'modules/robots/inmoov_urdf', units: [] },
];

const instances: InstanceInfo[] = [
    {
        instance: 'arm',
        args: ['so_arm101_urdf'],
        ports: [
            { unit: 'core.zenohd@arm', port: 21000 },
            { unit: 'core.api@arm', port: 21001 },
        ],
    },
    { instance: 'leg', ports: [{ unit: 'core.api@leg', port: 21002 }] },
];

const lucyModule: ModuleInfo = {
    id: 'lucy',
    module_type: 'core',
    path: 'modules/lucy',
    units: [
        { name: 'lucy.simulation@', module: 'lucy', kind: 'target', state: 'inactive', template: true, tags: ['robot'], args: [{ name: 'robot', module_type: 'robot' }] },
        { name: 'lucy.emulator@', module: 'lucy', kind: 'target', state: 'inactive', template: true, tags: ['robot'], args: [{ name: 'robot', module_type: 'robot' }] },
        {
            name: 'lucy.hardware@',
            module: 'lucy',
            kind: 'target',
            state: 'inactive',
            template: true,
            tags: ['robot'],
            args: [{ name: 'robot', module_type: 'robot' }],
            unavailable: 'needs module `hardware`',
        },
        { name: 'lucy.viewer@', module: 'lucy', kind: 'target', state: 'inactive', template: true, tags: ['robot'] },
    ],
};

function unit(name: string, state: ActiveState, tags?: string[]): UnitSummary {
    return { name, module: name.split('.')[0], kind: 'target', state, template: false, tags };
}

function moduleOf(id: string, module_type: string, units: UnitSummary[]): ModuleInfo {
    return { id, module_type, path: `modules/${id}`, units };
}

test('robotTemplates lists only the available robot-tagged targets that take a robot', () => {
    assert.deepEqual(robotTemplates([...modules, lucyModule]), [
        { module: 'lucy', template: 'lucy.emulator@' },
        { module: 'lucy', template: 'lucy.simulation@' },
    ]);
});

test('robotTemplates ignores untagged backend robot templates', () => {
    assert.deepEqual(robotTemplates(modules), []);
});

test('robotModules lists robot-typed modules sorted', () => {
    assert.deepEqual(robotModules(modules), ['inmoov_urdf', 'so_arm101_urdf']);
});

test('apiPort picks the api unit port of the instance', () => {
    assert.equal(apiPort(instances, 'arm'), 21001);
    assert.equal(apiPort(instances, 'leg'), 21002);
    assert.equal(apiPort(instances, 'missing'), undefined);
});

test('apiWsUrl goes through the panel origin proxy', () => {
    assert.equal(apiWsUrl(21001, { protocol: 'http:', host: 'robot.local:4004' }), 'ws://robot.local:4004/api-port/21001/ros');
    assert.equal(apiWsUrl(21001, { protocol: 'https:', host: 'panel.example' }), 'wss://panel.example/api-port/21001/ros');
});

test('apiPort tolerates an instance without ports', () => {
    assert.equal(apiPort([{ instance: 'bare' }], 'bare'), undefined);
});

test('robotTemplateOf stops the tagged target, not the backend under it', () => {
    const live = [
        moduleOf('hardware', 'backend', [unit('hardware.robot@arm', 'active')]),
        moduleOf('so_arm101_urdf', 'robot', [unit('so_arm101_urdf.robot@arm', 'active')]),
        moduleOf('lucy', 'core', [unit('lucy.hardware@arm', 'active', ['robot'])]),
    ];
    assert.equal(robotTemplateOf(live, 'arm'), 'lucy.hardware@');
});

test('robotTemplateOf prefers the robot module target when no tagged target runs', () => {
    const live = [
        moduleOf('emulator', 'backend', [unit('emulator.robot@arm', 'active')]),
        moduleOf('so_arm101_urdf', 'robot', [unit('so_arm101_urdf.robot@arm', 'active')]),
    ];
    assert.equal(robotTemplateOf(live, 'arm'), 'so_arm101_urdf.robot@');
});

test('robotTemplateOf ignores stopped units of an earlier use of the instance', () => {
    const live = [
        moduleOf('lucy', 'core', [unit('lucy.emulator@leg', 'inactive', ['robot'])]),
        moduleOf('emulator', 'backend', [unit('emulator.robot@leg', 'failed')]),
        moduleOf('gazebo', 'backend', [unit('gazebo.robot@leg', 'active')]),
    ];
    assert.equal(robotTemplateOf(live, 'leg'), 'gazebo.robot@');
    assert.equal(robotTemplateOf(live, 'missing'), undefined);
});

test('robotTemplateOf still finds a target that is stopping', () => {
    const stopping = { ...unit('lucy.emulator@arm', 'deactivating', ['robot']), job: 'stop' as const };
    assert.equal(robotTemplateOf([moduleOf('lucy', 'core', [stopping])], 'arm'), 'lucy.emulator@');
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
        { cmd: 'start', unit: 'emulator.robot@arm', args: ['so_arm101_urdf'] },
    ]);
});

test('stopRobot sends stop for the instance target', async () => {
    const { client, sent } = fakeClient([{ kind: 'done' }]);
    await stopRobot(client, 'emulator.robot@', 'arm');
    assert.deepEqual(sent, [{ cmd: 'stop', unit: 'emulator.robot@arm' }]);
});

test('instancePort only accepts lucyd ports', async () => {
    const { instancePort } = await import('../vite.config.ts');
    assert.equal(instancePort('/api-port/21001/ros'), 21001);
    assert.equal(instancePort('/api-port/21001/x?y=1'), 21001);
    assert.equal(instancePort('/api-port/22'), undefined);
    assert.equal(instancePort('/api-port/30000'), undefined);
    assert.equal(instancePort('/other/21001'), undefined);
});

test('instanceStack: ready once the robot target is active and no job is pending', () => {
    const unit = (name: string, kind: 'target' | 'service', state: 'active' | 'activating' | 'failed' | 'inactive', job?: 'start') =>
        ({ name, module: 'emulator', kind, state, template: false, job });
    const make = (units: ReturnType<typeof unit>[]): ModuleInfo[] => [
        { id: 'emulator', module_type: 'backend', path: 'm', units },
    ];
    const starting = instanceStack(make([
        unit('emulator.robot@arm', 'target', 'activating', 'start'),
        unit('core.config@arm', 'service', 'activating', 'start'),
        unit('core.config@other', 'service', 'active'),
    ]), 'arm');
    assert.equal(starting.ready, false);

    const up = instanceStack(make([
        unit('emulator.robot@arm', 'target', 'active'),
        unit('core.config@arm', 'service', 'active'),
    ]), 'arm');
    assert.equal(up.ready, true);
    assert.deepEqual(up.failed, []);

    // A failed `wants` member leaves the target active: it is reported, not hidden.
    const degraded = instanceStack(make([
        unit('emulator.robot@arm', 'target', 'active'),
        unit('core.config@arm', 'service', 'failed'),
    ]), 'arm');
    assert.equal(degraded.ready, true);
    assert.deepEqual(degraded.failed, ['core.config@arm']);

    assert.equal(instanceStack(make([]), 'arm').ready, false);
});

test('instanceStack: a stopped target of an earlier use does not hide the running one', () => {
    const live = [
        moduleOf('emulator', 'backend', [unit('emulator.robot@arm', 'inactive')]),
        moduleOf('gazebo', 'backend', [unit('gazebo.robot@arm', 'active')]),
        moduleOf('lucy', 'core', [unit('lucy.simulation@arm', 'active', ['robot'])]),
    ];
    assert.equal(instanceStack(live, 'arm').ready, true);
});

test('instanceStack: not ready while the backend restarts a unit, whatever an addon or a board bridge does', () => {
    const restarting = (module: string, type: string) => instanceStack([
        moduleOf('lucy', 'core', [unit('lucy.simulation@arm', 'active', ['robot'])]),
        moduleOf(module, type, [unit(`${module}.service@arm`, 'activating')]),
    ], 'arm').ready;
    assert.equal(restarting('gazebo', 'backend'), false);
    assert.equal(restarting('navigation', 'addon'), true);
    assert.equal(restarting('so_arm101_urdf', 'robot'), true);
});
