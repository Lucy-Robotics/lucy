/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ConfigurePipelineFeedbackNormalized } from '../../../Constants/hardwareConfigTypes.ts';
import type { WorkflowStepId, WorkflowStepSlice } from '../activateWorkflowStepTypes.ts';
import { pipelineSkipDetail } from '../pipelineSkip.ts';

export type BoardApplyMode = 'save' | 'build' | 'flash';

const TITLES: Partial<Record<WorkflowStepId, string>> = {
    validate: 'VALIDATE',
    activate: 'ACTIVATE',
    generate: 'GENERATE',
    build: 'BUILD',
    flash: 'FLASH',
    health: 'HEALTH CHECK',
};

const STEPS_BY_MODE: Record<BoardApplyMode, WorkflowStepId[]> = {
    save: ['validate', 'activate'],
    build: ['validate', 'activate', 'generate', 'build'],
    flash: ['validate', 'activate', 'generate', 'build', 'flash', 'health'],
};

const PIPELINE_PHASES: WorkflowStepId[] = ['generate', 'build', 'flash', 'health'];

const clamp = (value: number) => Math.max(0, Math.min(1, value));

export function overallPercent(steps: WorkflowStepSlice[]): number {
    const applicable = steps.filter((step) => step.status !== 'skipped');
    if (applicable.length === 0) return 0;
    const weight = 1 / applicable.length;
    let sum = 0;
    for (const step of applicable) {
        if (step.status === 'done') sum += weight;
        else if (step.status === 'running') {
            sum += weight * clamp(step.fraction);
            break;
        } else break;
    }
    return Math.round(sum * 100);
}

export function initialBoardSteps(mode: BoardApplyMode): WorkflowStepSlice[] {
    return STEPS_BY_MODE[mode].map((id) => ({
        id,
        title: TITLES[id] ?? id.toUpperCase(),
        status: 'pending',
        fraction: 0,
        detail: '',
    }));
}

export function advanceTo(
    steps: WorkflowStepSlice[],
    id: WorkflowStepId,
    patch: Partial<WorkflowStepSlice> = {},
): WorkflowStepSlice[] {
    const at = steps.findIndex((step) => step.id === id);
    if (at < 0 || steps[at].status === 'done') return steps;
    return steps.map((step, index) => {
        if (index < at && (step.status === 'pending' || step.status === 'running')) {
            return { ...step, status: 'done', fraction: 1, detail: 'OK' };
        }
        if (index === at) return { ...step, status: 'running', fraction: 0, detail: '', ...patch };
        return step;
    });
}

export function applyFeedback(
    steps: WorkflowStepSlice[],
    feedback: ConfigurePipelineFeedbackNormalized,
): WorkflowStepSlice[] {
    const phase = (feedback.phase || '').toLowerCase() as WorkflowStepId;
    if (!PIPELINE_PHASES.includes(phase)) return steps;
    const skipped = pipelineSkipDetail(feedback.detail);
    if (skipped) return advanceTo(steps, phase, { status: 'skipped', fraction: 0, detail: skipped });
    return advanceTo(steps, phase, { fraction: clamp(feedback.progress), detail: feedback.detail || phase });
}

export function finishSteps(steps: WorkflowStepSlice[]): WorkflowStepSlice[] {
    return steps.map((step) =>
        step.status === 'skipped' || step.status === 'done'
            ? step
            : { ...step, status: 'done', fraction: 1, detail: 'OK' },
    );
}

export function failSteps(steps: WorkflowStepSlice[]): WorkflowStepSlice[] {
    const target =
        steps.findIndex((step) => step.status === 'running') >= 0
            ? steps.findIndex((step) => step.status === 'running')
            : steps.findIndex((step) => step.status === 'pending');
    return steps.map((step, index) =>
        index === target ? { ...step, status: 'error', detail: step.detail || 'Failed' } : step,
    );
}
