/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { activateWorkflowHarness, feedback, result, type PipelineRun } from './activateWorkflowHarness.ts';

const linuxHostRun: PipelineRun = (id) => [
    feedback(id, 'generate', '', 1),
    feedback(id, 'build', 'skip build: host firmware is prebuilt', 0),
    feedback(id, 'flash', 'skip flash: Linux host firmware (linux_so_arm)', 0),
    feedback(id, 'reload', 'reloading'),
    result(id),
];
const rp2040Run: PipelineRun = (id) => [
    feedback(id, 'build', 'compiling'),
    feedback(id, 'flash', 'flashing rp2040_left_arm'),
    result(id, { boards_flashed: ['rp2040_left_arm'] }),
];
const harness = await activateWorkflowHarness();
const { messages, step } = harness;
harness.wetRun = linuxHostRun;

await harness.run({ boardsToFlash: ['linux_so_arm'] });

const goals = harness.sent.filter((call) => call.op === 'send_action_goal');
assert.deepEqual(
    goals.map(({ args }) => [args?.dry_run, args?.mapping_file]),
    [[true, 'default'], [false, 'default']],
    'the run after the activation names the preset it activated',
);

assert.deepEqual(messages, [], 'the workflow runs without errors');
assert.deepEqual([step('build')?.status, step('build')?.detail], ['skipped', 'Skipped (host firmware is prebuilt)'], 'a skipped build is shown as skipped');
assert.deepEqual([step('flash')?.status, step('flash')?.detail], ['skipped', 'Skipped (Linux host firmware (linux_so_arm))'], 'a Linux host board shows Flash as skipped, even after the run finishes');
assert.equal(step('reload')?.status, 'done', 'the reload still completes');
assert.equal(harness.current().workflowLastRunSucceeded, true, 'a run with skipped steps succeeds');

harness.wetRun = rp2040Run;
await harness.run();
assert.deepEqual([step('build')?.status, step('flash')?.status], ['done', 'done'], 'an rp2040 board still builds and flashes');
await harness.unmount();

console.log('activate workflow tests passed');
process.exit(0);
