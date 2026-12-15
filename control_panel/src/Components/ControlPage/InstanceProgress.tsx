/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Alert, Progress, Steps } from 'antd';
import { LoadingOutlined } from '@ant-design/icons';
import { LucyLoader } from '../LucyLoader.tsx';
import type { InstanceStack, InstanceUnit } from '../../Services/lucyd/instances.ts';
const ACCENT = 'var(--color-highlight)';

interface InstanceProgressProps {
    instance: string;
    stack: InstanceStack;
    isConnected: boolean;
}

type StepStatus = 'wait' | 'process' | 'finish' | 'error';

function stepStatus(unit: InstanceUnit): StepStatus {
    if (unit.state === 'failed') return 'error';
    if (unit.state === 'active' && !unit.job) return 'finish';
    if (unit.state === 'inactive' && !unit.job) return 'wait';
    return 'process';
}

/** Start-up screen of a lucyd instance: one step per unit, then the ROS bridge connection. */
export function InstanceProgress({ instance, stack, isConnected }: InstanceProgressProps) {
    const steps = [
        ...stack.units.map((unit) => ({ title: unit.name, status: stepStatus(unit) })),
        { title: 'Connecting to the ROS bridge', status: (isConnected ? 'finish' : 'process') as StepStatus },
    ];
    const done = steps.filter((step) => step.status === 'finish').length;
    const firstPending = steps.findIndex((step) => step.status !== 'finish');
    const failure = stack.failed.length > 0 ? `Failed: ${stack.failed.join(', ')}. Check the Units page.` : null;

    return (
        <LucyLoader
            title="LUCY IS STARTING…"
            label={`INSTANCE: ${instance.toUpperCase()}`}
            detail={stack.units.length === 0 ? 'Waiting for the instance units' : undefined}
            showSpinner={!failure}
        >
            <div style={{ width: 'min(420px, 100%)', marginTop: 24 }}>
                <Progress
                    className="lucy-progress"
                    percent={Math.round((done / steps.length) * 100)}
                    status={failure ? 'exception' : 'active'}
                    strokeColor={ACCENT}
                />
                <Steps
                    direction="vertical"
                    size="small"
                    current={firstPending === -1 ? steps.length : firstPending}
                    items={steps.map((step, i) => ({
                        title: step.title,
                        status: step.status,
                        icon: step.status === 'process' && i === firstPending
                            ? <LoadingOutlined style={{ color: ACCENT }} />
                            : undefined,
                    }))}
                    style={{ marginTop: 16 }}
                />
                {failure && <Alert type="error" showIcon message={failure} />}
            </div>
        </LucyLoader>
    );
}
