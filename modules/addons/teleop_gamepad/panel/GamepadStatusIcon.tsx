/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Button, theme, Tooltip } from 'antd';
import { ControlOutlined } from '@ant-design/icons';
import { useDualSenseDevice } from './dualsense/index.ts';

export function GamepadStatusIcon({ gamepad, boostHeld }: { gamepad: string | null; boostHeld: boolean }) {
    const { token } = theme.useToken();
    const { supported, device, connect } = useDualSenseDevice();
    const canConnect = supported && !device;
    const state = gamepad ? `${gamepad} connected` : 'No gamepad, press a button to wake it';
    const hint = canConnect ? `${state}. Click to connect the DualSense light and R2 feedback.` : state;

    return (
        <>
            {device && <device.StiffR2 device={device.hid} stiff={boostHeld} />}
            <Tooltip title={hint}>
                <Button
                    type="text"
                    size="small"
                    aria-label={hint}
                    style={{ cursor: canConnect ? 'pointer' : 'default' }}
                    icon={<ControlOutlined style={{ color: gamepad ? token.colorSuccess : token.colorTextQuaternary }} />}
                    onClick={canConnect ? connect : undefined}
                />
            </Tooltip>
        </>
    );
}
