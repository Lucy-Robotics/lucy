/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { after, beforeEach, test } from 'node:test';
import assert from 'node:assert/strict';
import { act, render, waitFor } from './react-harness.ts';
import { fakePipeline } from './fakePipeline.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';

const React = await import('react');
const { ActiveHardwareRosProvider, useActiveHardwareRos } = await import('../src/contexts/ActiveHardwareRosContext.tsx');
const { useOffsetTrims } = await import('../src/features/hardwareConfiguration/offsets/useOffsetTrims.ts');
const { parseHardwareConfigYaml } = await import('../src/Utils/hardwareConfigYaml.ts');

const robot = { yaml: '', flashed: '', saveAnswer: {}, reloads: true };
const FAILED = { success: false, message: 'flash done for board_a, but the reload failed: no answer', boards_flashed: ['board_a'], errors: [] };

const ros = fakeRosConnection({
    services: {
        '/config/get': () => ({ success: true, robot_package: 'r', config_yaml: robot.yaml, config_name: 'mine', flashed_config_name: robot.flashed }),
        '/config/save': (args: { config_yaml: string }) => {
            const answer = { success: true, message: '', validation_errors: [], ...robot.saveAnswer };
            if (answer.success) robot.yaml = args.config_yaml;
            return answer;
        },
    },
});
fakePipeline(ros, () => {
    robot.flashed = '';
    return robot.reloads ? { success: true, message: 'pipeline completed' } : FAILED;
});
await ros.setConnection('connected');

let trims: ReturnType<typeof useOffsetTrims>;
let hardware: ReturnType<typeof useActiveHardwareRos>;
function Probe() {
    trims = useOffsetTrims();
    hardware = useActiveHardwareRos();
    return null;
}

const savedOffset = () => (parseHardwareConfigYaml(robot.yaml).actuators as { offset: number }[])[0].offset;
const goals = () => ros.operations().filter((operation) => operation.startsWith('send_action_goal')).length;
const apply = () => act(async () => { await trims.apply(); });

async function openTab() {
    const view = await render(React.createElement(ActiveHardwareRosProvider, null, React.createElement(Probe)));
    assert.ok(await waitFor(() => trims.actuators.length === 1));
    await act(async () => trims.setCorrection('pan_joint', 0.1));
    return view;
}

beforeEach(() => {
    robot.yaml = 'actuators:\n  - { id: pan, urdf_joint: pan_joint, offset: 3, default: 3, limit_min: 2, limit_max: 4 }\n';
    robot.flashed = 'mine';
    robot.saveAnswer = {};
    robot.reloads = true;
});

after(() => { setImmediate(() => process.exit()); });

test('applying again after a failed reload runs the pipeline without adding the correction twice', async () => {
    const view = await openTab();
    const goalsBefore = goals();
    robot.reloads = false;
    await apply();
    assert.equal(trims.phase, 'failed');
    assert.equal(savedOffset(), 2.9);

    robot.reloads = true;
    await apply();
    assert.equal(savedOffset(), 2.9);
    assert.equal(goals() - goalsBefore, 2);
    assert.equal(trims.phase, 'applied');
    assert.deepEqual(trims.applied?.trimmed.map((t) => t.offsetAfter), [2.9]);
    assert.equal(trims.canApply, false);
    await view.unmount();
});

test('a failed reload clears the saved corrections, keeps APPLY enabled and refreshes the FLASHED tag', async () => {
    const view = await openTab();
    assert.equal(hardware.serverFlashedConfigName, 'mine');
    robot.reloads = false;
    await apply();
    assert.equal(trims.pendingCount, 0);
    assert.equal(hardware.serverFlashedConfigName, '');
    assert.equal(trims.canApply, true);
    await view.unmount();
});

test('a refused save keeps the corrections and does not run the pipeline', async () => {
    const view = await openTab();
    const goalsBefore = goals();
    robot.saveAnswer = { success: false, message: 'disk full' };
    await apply();
    assert.deepEqual([trims.phase, trims.detail, trims.pendingCount], ['failed', 'disk full', 1]);
    assert.equal(goals(), goalsBefore);
    await view.unmount();
});
