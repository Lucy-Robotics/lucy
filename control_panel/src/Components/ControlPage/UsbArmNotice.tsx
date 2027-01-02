/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Button, Tooltip } from 'antd';
import { useUsbArm } from '../../hooks/useUsbArm.ts';
import { useIsTourCompleted } from '../../features/controlTour/tourCompletion.ts';
import { ToolbarNotice } from './ToolbarNotice.tsx';

interface UsbArmNoticeProps {
    robotName: string;
    blockedReason: string | null;
    onConnect: () => void;
}

export const UsbArmNotice = ({ robotName, blockedReason, onConnect }: UsbArmNoticeProps) => {
    const { arm, dismiss } = useUsbArm();
    const isTourCompleted = useIsTourCompleted();
    if (!arm || !isTourCompleted) return null;
    return (
        <ToolbarNotice tone="offer" onDismiss={dismiss}>
            <span className="toolbar-notice-text">{arm === 'follower' ? robotName : 'USB arm'} detected</span>
            <Tooltip title={blockedReason}>
                {/* A disabled button fires no pointer events, so the wrapper carries the tooltip. */}
                <span>
                    <Button type="primary" size="small" disabled={blockedReason !== null} onClick={onConnect}>Connect</Button>
                </span>
            </Tooltip>
        </ToolbarNotice>
    );
};
