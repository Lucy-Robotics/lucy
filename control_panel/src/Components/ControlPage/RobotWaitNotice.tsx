/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Tooltip } from 'antd';
import { CloseOutlined } from '@ant-design/icons';
import type { RobotWait } from '../../hooks/useRobotWait.ts';

interface RobotWaitNoticeProps {
    wait: RobotWait;
    onDismiss: () => void;
    onRetry: () => void;
    onConnect: () => void;
}

export function RobotWaitNotice({ wait: { reason, problem }, onDismiss, onRetry, onConnect }: RobotWaitNoticeProps) {
    if (!problem) return <div className="chamfer-box wait-notice" role="status"><span className="wait-problem-text">{reason}</span></div>;
    return (
        <div className="chamfer-box control-error wait-problem" role="alert">
            <Tooltip title={problem.detail}>
                <span className="wait-problem-text">{reason}</span>
            </Tooltip>
            {problem.fix === 'dismiss'
                ? <button type="button" aria-label="Dismiss" onClick={onDismiss}><CloseOutlined /></button>
                : problem.fix === 'connect'
                    ? <button type="button" onClick={onConnect}>Connect</button>
                    : <button type="button" onClick={onRetry}>Retry</button>}
        </div>
    );
}
