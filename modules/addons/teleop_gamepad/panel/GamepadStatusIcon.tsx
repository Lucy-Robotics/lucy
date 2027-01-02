/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Button, theme, Tooltip } from 'antd';
import { ControlOutlined } from '@ant-design/icons';
import { useDualSense } from './useDualSense.ts';

export function GamepadStatusIcon({ gamepad, boostHeld }: { gamepad: string | null; boostHeld: boolean }) {
    const { token } = theme.useToken();
    const dualSense = useDualSense(boostHeld);
    const canConnect = dualSense.supported && !dualSense.connected;
    const state = gamepad ? `${gamepad} connected` : 'No gamepad, press a button to wake it';
    const hint = canConnect ? `${state}. Click to connect the DualSense light and R2 feedback.` : state;

    return (
        <Tooltip title={hint}>
            <Button
                type="text"
                size="small"
                aria-label={hint}
                style={{ cursor: canConnect ? 'pointer' : 'default' }}
                icon={<ControlOutlined style={{ color: gamepad ? token.colorSuccess : token.colorTextQuaternary }} />}
                onClick={canConnect ? dualSense.connect : undefined}
            />
        </Tooltip>
    );
}
