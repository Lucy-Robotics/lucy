/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { Progress } from 'antd';
import { UI_ACCENT_GREEN } from '../../../Constants/uiTheme.ts';
import type { WorkflowStepSlice } from '../activateWorkflowStepTypes.ts';
import { WorkflowStepCard } from '../components/WorkflowStepCard.tsx';
import { overallPercent } from './boardWorkflow.ts';

interface Props {
    steps: WorkflowStepSlice[];
    running: boolean;
}

export const BoardWorkflowProgress: React.FC<Props> = ({ steps, running }) => (
    <div data-testid="board-workflow">
        <Progress
            percent={overallPercent(steps)}
            status={running ? 'active' : undefined}
            strokeColor={UI_ACCENT_GREEN}
        />
        <div
            style={{
                display: 'grid',
                gridTemplateColumns: `repeat(${Math.min(steps.length, 5)}, 1fr)`,
                gap: 8,
                marginTop: 12,
            }}
        >
            {steps.map((step) => (
                <WorkflowStepCard key={step.id} step={step} />
            ))}
        </div>
    </div>
);
