/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Button, theme, Tooltip } from 'antd';
import { ControlOutlined } from '@ant-design/icons';
import type { Rgb } from './dualsenseReport.ts';
import { useDualSense } from './useDualSense.ts';

const IN_CONTROL: Rgb = [0, 255, 0];
const NOT_IN_CONTROL: Rgb = [0, 0, 255];

export function GamepadStatusIcon({ gamepad, inControl, boostHeld }: { gamepad: string | null; inControl: boolean; boostHeld: boolean }) {
    const { token } = theme.useToken();
    const dualSense = useDualSense(inControl ? IN_CONTROL : NOT_IN_CONTROL, boostHeld);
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
