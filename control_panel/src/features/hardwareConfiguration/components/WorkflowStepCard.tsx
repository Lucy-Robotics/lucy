/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import {
    CheckCircleOutlined,
    CloseCircleOutlined,
    LoadingOutlined,
    MinusCircleOutlined,
} from '@ant-design/icons';
import { Card, Progress, Space, Typography } from 'antd';
import {
    UI_ACCENT_GREEN,
    UI_BORDER_MUTED,
    UI_BORDER_SOFT,
    UI_CARD_SURFACE_STYLE,
    UI_ERROR,
    UI_TEXT_PRIMARY_ON_DARK,
    UI_TEXT_SECONDARY_MUTED,
    UI_WARNING,
} from '../../../Constants/uiTheme.ts';
import type { WorkflowStepRuntimeStatus, WorkflowStepSlice } from '../activateWorkflowStepTypes.ts';

const { Text } = Typography;

function stepIcon(status: WorkflowStepRuntimeStatus) {
    if (status === 'done') return <CheckCircleOutlined style={{ color: UI_ACCENT_GREEN }} />;
    if (status === 'error') return <CloseCircleOutlined style={{ color: UI_ERROR }} />;
    if (status === 'skipped') return <MinusCircleOutlined style={{ color: UI_TEXT_SECONDARY_MUTED }} />;
    if (status === 'running') return <LoadingOutlined style={{ color: UI_ACCENT_GREEN }} />;
    return (
        <span
            style={{
                display: 'inline-block',
                width: 14,
                height: 14,
                borderRadius: '50%',
                border: `2px solid ${UI_BORDER_SOFT}`,
            }}
        />
    );
}

export function WorkflowStepCard({ step }: { step: WorkflowStepSlice }) {
    return (
        <Card
            size="small"
            style={{
                ...UI_CARD_SURFACE_STYLE,
                borderColor: step.status === 'running' ? UI_ACCENT_GREEN : UI_BORDER_MUTED,
                opacity: step.status === 'pending' ? 0.75 : 1,
            }}
        >
            <Space direction="vertical" size={4} style={{ width: '100%' }}>
                <Space size={6}>
                    {stepIcon(step.status)}
                    <Text strong style={{ color: UI_TEXT_PRIMARY_ON_DARK, fontSize: 12 }}>
                        {step.title}
                    </Text>
                </Space>
                {step.status === 'running' ? (
                    <Progress
                        percent={Math.round(step.fraction * 100)}
                        size="small"
                        showInfo={false}
                        strokeColor={UI_WARNING}
                    />
                ) : null}
                {step.detail ? (
                    <Text
                        type={step.status === 'error' ? 'danger' : 'secondary'}
                        style={{
                            fontSize: 10,
                            lineHeight: 1.3,
                            whiteSpace: 'pre-wrap',
                            wordBreak: 'break-word',
                        }}
                    >
                        {step.detail}
                    </Text>
                ) : null}
            </Space>
        </Card>
    );
}
