import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
    PANEL_UNIT,
    allStopped,
    launchRobots,
    launchSections,
    liveUnitsOf,
    planStart,
    robotOfInstance,
    runningRobot,
    startCommand,
    shortName,
    unitsOf,
} from '../src/Services/lucyd/launch.ts';
import type { ActiveState, InstanceInfo, JobKind, ModuleInfo, UnitSummary } from '../src/Services/lucyd/types.ts';

function unit(name: string, module: string, extra: Partial<UnitSummary> = {}): UnitSummary {
    return { name, module, kind: 'target', state: 'inactive', template: false, ...extra };
}

function robotTemplate(name: string): UnitSummary {
    return unit(name, 'lucy', { template: true, tags: ['robot'], args: [{ name: 'robot', module_type: 'robot' }], description: `${name} desc` });
}

function instanceOf(template: string, robot: string, state: ActiveState, job?: JobKind): UnitSummary {
    return unit(`${template}${robot}`, 'lucy', { instance_of: template, state, job });
}

function workspace(extraUnits: UnitSummary[] = []): ModuleInfo[] {
    return [
        {
            id: 'lucy',
            module_type: 'core',
            path: 'modules/lucy',
            units: [
                robotTemplate('lucy.emulator@'),
                robotTemplate('lucy.simulation@'),
                robotTemplate('lucy.hardware@'),
                unit('lucy.internal', 'lucy'),
                ...extraUnits,
            ],
        },
        {
            id: 'control_panel',
            module_type: 'interface',
            path: 'control_panel',
            units: [unit(PANEL_UNIT, 'control_panel', { kind: 'service', tags: ['interfaces'] })],
        },
        {
            id: 'foxglove',
            module_type: 'tool',
            path: 'modules/tools/foxglove',
            units: [
                unit('foxglove.bridge', 'foxglove', { kind: 'service', tags: ['tools'] }),
                unit('foxglove.broken', 'foxglove', { tags: ['tools'], unavailable: 'missing dependency' }),
            ],
        },
        { id: 'so_arm101_urdf', module_type: 'robot', path: 'modules/robots/so_arm101_urdf', units: [] },
        { id: 'koch_urdf', module_type: 'robot', path: 'modules/robots/koch_urdf', units: [] },
    ];
}

const emulator = robotTemplate('lucy.emulator@');
const simulation = robotTemplate('lucy.simulation@');

test('launchSections puts the robot section first and skips the panel, instances and unavailable units', () => {
    const modules = workspace([instanceOf('lucy.emulator@', 'koch_urdf', 'active')]);
    const sections = launchSections(modules);
    assert.deepEqual(
        sections.map((section) => [section.tag, section.takesRobot]),
        [
            ['robot', true],
            ['tools', false],
        ],
    );
    assert.deepEqual(
        sections[0].units.map((entry) => entry.name),
        ['lucy.emulator@', 'lucy.simulation@', 'lucy.hardware@'],
    );
    assert.deepEqual(
        sections[1].units.map((entry) => entry.name),
        ['foxglove.bridge'],
    );
});

for (const emulatorTags of [['robot', 'simulation', 'no-physics'], ['robot', 'no-physics']]) {
    for (const backend of ['lucy.mujoco@', 'lucy.hardware@']) {
        test(`a robot on ${backend} is seen running next to an emulator tagged ${emulatorTags.join(', ')}`, () => {
            const modules = workspace([robotTemplate('lucy.mujoco@'), instanceOf(backend, 'koch_urdf', 'active')]);
            const tags: Record<string, string[]> = { 'lucy.emulator@': emulatorTags, 'lucy.simulation@': ['robot', 'simulation'], 'lucy.mujoco@': ['robot', 'simulation'] };
            for (const entry of modules[0].units) entry.tags = tags[entry.name] ?? entry.tags;
            assert.deepEqual(launchSections(modules).filter(({ takesRobot }) => takesRobot).map(({ tag }) => tag), ['robot']);
            assert.equal(runningRobot(modules, [])?.backend.name, backend);
            assert.equal(robotOfInstance(modules, [], 'koch_urdf')?.backend.name, backend);
        });
    }
}

test('launchRobots lists the installed modules the robot templates take', () => {
    assert.deepEqual(launchRobots(workspace()), ['koch_urdf', 'so_arm101_urdf']);
});

test('startCommand gives the robot and leaves the instance name to lucyd', () => {
    assert.equal(shortName(emulator), 'emulator');
    assert.deepEqual(startCommand(emulator, 'koch_urdf'), { cmd: 'start', unit: 'lucy.emulator@', args: ['koch_urdf'] });
    assert.equal(startCommand(emulator, undefined), undefined);
    assert.deepEqual(startCommand(unit('foxglove.bridge', 'foxglove'), undefined), { cmd: 'start', unit: 'foxglove.bridge' });
    const robot = { name: 'robot', module_type: 'robot' };
    const world = { name: 'world', choices: ['cube', 'default'], default: 'default' };
    const argsOf = (args: UnitSummary['args']) => startCommand({ ...emulator, args }, 'koch_urdf')?.args;
    assert.deepEqual(argsOf([robot, world]), ['koch_urdf']);
    assert.deepEqual(argsOf([world, robot]), ['default', 'koch_urdf']);
});

test('unitsOf reads the robot from the instance arg, then from the instance name', () => {
    const modules = workspace([
        instanceOf('lucy.emulator@', 'koch_urdf', 'active'),
        instanceOf('lucy.emulator@', 'custom', 'activating', 'start'),
        instanceOf('lucy.emulator@', 'so_arm101_urdf', 'inactive'),
    ]);
    const instances: InstanceInfo[] = [{ instance: 'custom', args: ['so_arm101_urdf'] }];
    assert.deepEqual(
        unitsOf(modules, instances, emulator).map((entry) => [entry.name, entry.robot]),
        [
            ['lucy.emulator@koch_urdf', 'koch_urdf'],
            ['lucy.emulator@custom', 'so_arm101_urdf'],
        ],
    );
});

test('a failed instance is listed but not live', () => {
    const modules = workspace([instanceOf('lucy.emulator@', 'koch_urdf', 'failed')]);
    assert.equal(unitsOf(modules, [], emulator).length, 1);
    assert.equal(liveUnitsOf(modules, [], emulator).length, 0);
});

test('planStart with nothing running starts the template with the robot as argument', () => {
    const modules = workspace();
    const [backends] = launchSections(modules);
    assert.deepEqual(planStart(modules, [], backends, emulator, 'koch_urdf'), {
        stops: [],
        start: { cmd: 'start', unit: 'lucy.emulator@', args: ['koch_urdf'] },
    });
    assert.equal(planStart(modules, [], backends, emulator, undefined), undefined);
});

test('planStart stops the other backend and the same backend on another robot', () => {
    const modules = workspace([
        instanceOf('lucy.emulator@', 'so_arm101_urdf', 'active'),
        instanceOf('lucy.simulation@', 'koch_urdf', 'deactivating', 'stop'),
    ]);
    const [backends] = launchSections(modules);
    assert.deepEqual(planStart(modules, [], backends, emulator, 'koch_urdf')?.stops, [
        'lucy.emulator@so_arm101_urdf',
        'lucy.simulation@koch_urdf',
    ]);
    // Starting what already runs stops nothing else of itself.
    assert.deepEqual(planStart(modules, [], backends, simulation, 'koch_urdf')?.stops, ['lucy.emulator@so_arm101_urdf']);
});

test('planStart targets the instance that already runs this robot, whatever its name', () => {
    const modules = workspace([instanceOf('lucy.emulator@', 'left', 'active')]);
    const [backends] = launchSections(modules);
    assert.deepEqual(planStart(modules, [{ instance: 'left', args: ['koch_urdf'] }], backends, emulator, 'koch_urdf'), {
        stops: [],
        start: { cmd: 'start', unit: 'lucy.emulator@left' },
    });
});

test('planStart outside a robot section stops nothing', () => {
    const modules = workspace([instanceOf('lucy.emulator@', 'koch_urdf', 'active')]);
    const tools = launchSections(modules)[1];
    const bridge = tools.units[0];
    assert.deepEqual(planStart(modules, [], tools, bridge, 'koch_urdf'), {
        stops: [],
        start: { cmd: 'start', unit: 'foxglove.bridge' },
    });
});

test('allStopped waits for every unit to be inactive or failed with no job', () => {
    const stopping = workspace([instanceOf('lucy.emulator@', 'koch_urdf', 'deactivating', 'stop')]);
    assert.equal(allStopped(stopping, ['lucy.emulator@koch_urdf']), false);
    const failed = workspace([instanceOf('lucy.emulator@', 'koch_urdf', 'failed')]);
    assert.equal(allStopped(failed, ['lucy.emulator@koch_urdf']), true);
    // An instance lucyd no longer lists is down too.
    assert.equal(allStopped(workspace(), ['lucy.emulator@koch_urdf']), true);
});
