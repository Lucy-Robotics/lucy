/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { after, beforeEach, test } from 'node:test';
import { act } from './react-harness.ts';
import { activateWorkflowHarness, feedback, result } from './activateWorkflowHarness.ts';

const { startConfigurePipeline } = await import('../src/Services/ros/handlers/ConfigurePipeline.handler.ts');

const harness = await activateWorkflowHarness();
const { step, messages } = harness;
const status = (id: string) => step(id)?.status;
const silent = () => [];

beforeEach(() => {
    harness.dryRun = (id) => [result(id)];
    harness.wetRun = (id) => [result(id)];
    harness.refetches = 0;
    harness.sent.length = 0;
    messages.length = 0;
});

after(async () => {
    await harness.unmount();
    setImmediate(() => process.exit());
});

const abortAfter = (phase: string, detail: string) => (id: string) => {
    queueMicrotask(() => harness.current().abortWorkflow());
    return [feedback(id, phase, detail)];
};

test('build only shows Reload as skipped before, during and after the run', async () => {
    await act(() => harness.current().resetWorkflowPresentation(false, true, false));
    assert.deepEqual([status('reload'), step('reload')?.detail], ['skipped', 'Skipped (build only)']);

    harness.wetRun = abortAfter('build', 'compiling');
    await harness.run({ buildOnly: true });
    assert.deepEqual([status('build'), status('reload')], ['error', 'skipped']);

    harness.wetRun = (id) => [feedback(id, 'build', 'compiling'), result(id)];
    await harness.run({ buildOnly: true });
    for (const id of ['flash', 'reload']) {
        assert.deepEqual([status(id), step(id)?.detail], ['skipped', 'Skipped (build only)'], id);
    }
    assert.equal(status('build'), 'done');
    assert.equal(harness.current().workflowLastRunSucceeded, true);
});

test('build only builds the chosen preset without activating it', async () => {
    await harness.run({ buildOnly: true });

    const goals = harness.sent.filter((call) => call.op === 'send_action_goal');
    assert.deepEqual(goals.map(({ args }) => [args?.dry_run, args?.mapping_file]), [[true, 'default'], [false, 'default']]);
    assert.deepEqual(harness.sent.filter((call) => call.service === '/config/activate'), []);
    assert.deepEqual([status('activate'), step('activate')?.detail], ['skipped', 'Skipped (build only)']);

    await harness.run();
    assert.equal(harness.sent.filter((call) => call.service === '/config/activate').length, 1);
});

test('a partial flash shows the confirmed boards and the errors, then refetches the active hardware', async () => {
    harness.wetRun = (id) => [
        feedback(id, 'flash', 'flashing'),
        result(id, {
            success: false,
            message: 'Flash failed',
            boards_flashed: ['board_a'],
            errors: ['board_b: no answer'],
        }, 6),
    ];
    await harness.run();

    assert.equal(status('flash'), 'error');
    assert.equal(step('flash')?.detail, 'Flash failed\nboard_b: no answer\nConfirmed flashed: board_a');
    assert.deepEqual(messages, ['Flash failed']);
    assert.equal(harness.current().workflowLastRunSucceeded, false);
    assert.equal(harness.refetches, 2);
});

test('a reload failure after a complete flash leaves Flash done and Reload in error', async () => {
    harness.wetRun = (id) => [
        feedback(id, 'flash', 'flashing'),
        feedback(id, 'reload', 'restarting'),
        result(id, { success: false, message: 'Reload failed', boards_flashed: ['board_a'] }, 6),
    ];
    await harness.run();

    assert.deepEqual([status('flash'), status('reload')], ['done', 'error']);
    assert.match(step('reload')?.detail ?? '', /Confirmed flashed: board_a/);
    assert.equal(harness.refetches, 2);
});

test('a failure after the last board but before the reload stays on Flash', async () => {
    harness.wetRun = (id) => [
        feedback(id, 'flash', 'flashing'),
        result(id, { success: false, message: 'pipeline failed: disk full', boards_flashed: ['rp2040_left_arm'] }, 6),
    ];
    await harness.run();

    assert.deepEqual([status('flash'), status('reload')], ['error', 'pending']);
    assert.match(step('flash')?.detail ?? '', /disk full\nConfirmed flashed: rp2040_left_arm/);
});

test('simulation only wins over a build only choice left on', async () => {
    harness.wetRun = (id) => [feedback(id, 'reload', 'restarting'), result(id)];
    await harness.run({ buildOnly: true, simulationOnly: true, boardsToFlash: [] });

    assert.equal(status('reload'), 'done');
    assert.equal(harness.sent.at(-1)?.args?.build_only, false);
});

test('a transport error is reported as no result, not as a hardware result', async () => {
    harness.wetRun = (id) => [
        feedback(id, 'flash', 'flashing'),
        { op: 'action_result', id, status: 0, result: false, values: 'bridge lost the goal' },
    ];
    await harness.run();

    assert.equal(status('flash'), 'error');
    assert.equal(step('flash')?.detail, 'ConfigurePipeline returned no result: bridge lost the goal');
    assert.equal(harness.refetches, 2);
});

test('a failed dry run does not refetch the active hardware', async () => {
    harness.dryRun = (id) => [result(id, { success: false, message: 'Invalid mapping' }, 6)];
    await harness.run();

    assert.equal(status('validate'), 'error');
    assert.equal(harness.refetches, 0);
});

test('abort says the cancel was requested and that a board being written finishes first', async () => {
    harness.wetRun = abortAfter('build', 'skip build: host firmware is prebuilt');
    await harness.run();

    const expected = 'Cancel requested. A board being written finishes first.';
    assert.deepEqual(messages, [expected]);
    assert.deepEqual([status('flash'), step('flash')?.detail], ['error', expected]);
    assert.equal(harness.sent.at(-1)?.op, 'cancel_action_goal');
    assert.equal(harness.refetches, 2);
});

test('abort between the dry run and the wet run stops before generate', async () => {
    await harness.run({ refreshSavedConfigs: async () => harness.current().abortWorkflow() });

    const goals = harness.sent.filter((call) => call.op === 'send_action_goal');
    assert.deepEqual(goals.map((goal) => goal.args?.dry_run), [true]);
    assert.deepEqual(messages, ['Cancelled before generate. The preset is already active.']);
    assert.deepEqual([status('activate'), status('generate')], ['done', 'error']);
    assert.equal(harness.current().workflowRunning, false);

    await harness.run();
    assert.equal(harness.current().workflowLastRunSucceeded, true);
});

test('the local timeout says the run may still be going on', async () => {
    harness.wetRun = silent;
    const goal = { robot_package: 'r', mapping_file: '', boards_to_flash: [], dry_run: false, build_only: false };
    await assert.rejects(startConfigurePipeline(goal, undefined, 1).promise, /The run may still be going on\./);
});
