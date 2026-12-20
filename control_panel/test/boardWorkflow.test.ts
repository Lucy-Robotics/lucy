import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
    advanceTo,
    applyFeedback,
    failSteps,
    finishSteps,
    initialBoardSteps,
    overallPercent,
} from '../src/features/hardwareConfiguration/boards/boardWorkflow.ts';

const feedback = (phase: string, progress: number, detail = '') => ({ phase, progress, detail }) as never;

const statuses = (steps: ReturnType<typeof initialBoardSteps>) => steps.map((step) => `${step.id}:${step.status}`);

test('a flash run lists validate, activate, generate, build, flash and the health check', () => {
    assert.deepEqual(initialBoardSteps('flash').map((step) => step.id), ['validate', 'activate', 'generate', 'build', 'flash', 'health']);
});

test('a build run has no flash step and a save run stops after activate', () => {
    assert.deepEqual(initialBoardSteps('build').map((step) => step.id), ['validate', 'activate', 'generate', 'build']);
    assert.deepEqual(initialBoardSteps('save').map((step) => step.id), ['validate', 'activate']);
});

test('moving to a step completes the ones before it', () => {
    const steps = advanceTo(advanceTo(initialBoardSteps('flash'), 'validate'), 'activate');
    assert.deepEqual(statuses(steps), [
        'validate:done',
        'activate:running',
        'generate:pending',
        'build:pending',
        'flash:pending',
        'health:pending',
    ]);
});

test('pipeline phases drive their own step and complete the previous ones', () => {
    let steps = advanceTo(initialBoardSteps('flash'), 'generate');
    steps = applyFeedback(steps, feedback('build', 0.4, 'compiling'));
    assert.deepEqual(statuses(steps).slice(2), ['generate:done', 'build:running', 'flash:pending', 'health:pending']);
    assert.equal(steps[3].fraction, 0.4);
    assert.equal(steps[3].detail, 'compiling');
});

test('the overall percent never goes down when the pipeline phase changes', () => {
    let steps = advanceTo(initialBoardSteps('flash'), 'generate');
    const seen: number[] = [overallPercent(steps)];
    for (const [phase, progress] of [
        ['generate', 0.5],
        ['generate', 1],
        ['build', 0],
        ['build', 0.9],
        ['flash', 0],
        ['flash', 0.5],
        ['health', 0],
        ['health', 1],
    ] as const) {
        steps = applyFeedback(steps, feedback(phase, progress));
        seen.push(overallPercent(steps));
    }
    assert.deepEqual(seen, [...seen].sort((a, b) => a - b));
});

test('a skipped phase is marked skipped and stays out of the percent', () => {
    let steps = advanceTo(initialBoardSteps('flash'), 'generate');
    steps = applyFeedback(steps, feedback('build', 0, 'skip build: no serial_id'));
    assert.equal(steps[3].status, 'skipped');
    assert.match(steps[3].detail, /^Skipped/);
    steps = applyFeedback(steps, feedback('flash', 0.5));
    assert.equal(steps[3].status, 'skipped');
    assert.equal(steps[4].status, 'running');
});

test('unknown pipeline phases leave the steps untouched', () => {
    const steps = initialBoardSteps('flash');
    assert.equal(applyFeedback(steps, feedback('selection', 0.5)), steps);
});

test('finishing completes every step except the skipped ones', () => {
    let steps = advanceTo(initialBoardSteps('flash'), 'generate');
    steps = applyFeedback(steps, feedback('build', 0, 'skip build: no serial_id'));
    const done = finishSteps(steps);
    assert.deepEqual(statuses(done).slice(2), ['generate:done', 'build:skipped', 'flash:done', 'health:done']);
    assert.equal(overallPercent(done), 100);
});

test('a failed step keeps the last message of the pipeline as its reason', () => {
    const running = applyFeedback(
        advanceTo(initialBoardSteps('flash'), 'generate'),
        feedback('flash', 0.9, 'flash failed for rp2040_torso_head: boom'),
    );
    const failed = failSteps(running);
    assert.equal(failed[4].status, 'error');
    assert.equal(failed[4].detail, 'flash failed for rp2040_torso_head: boom');
});

test('a failed step with no message falls back to Failed', () => {
    const failed = failSteps(advanceTo(initialBoardSteps('flash'), 'validate'));
    assert.equal(failed[0].detail, 'Failed');
});

test('a failure marks the running step in error and keeps the earlier ones done', () => {
    const steps = failSteps(applyFeedback(advanceTo(initialBoardSteps('flash'), 'generate'), feedback('build', 0.2)));
    assert.deepEqual(statuses(steps), [
        'validate:done',
        'activate:done',
        'generate:done',
        'build:error',
        'flash:pending',
        'health:pending',
    ]);
});

test('the health check phase completes the flash step and shows its own detail', () => {
    let steps = advanceTo(initialBoardSteps('flash'), 'flash');
    steps = applyFeedback(steps, feedback('health', 0.5, 'checking rp2040_torso_head'));
    assert.deepEqual(statuses(steps).slice(4), ['flash:done', 'health:running']);
    assert.equal(steps[5].detail, 'checking rp2040_torso_head');
});
