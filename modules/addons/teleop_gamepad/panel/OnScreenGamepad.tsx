/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Typography } from 'antd';
import { OnScreenControls, type OnScreenControlsProps } from './OnScreenControls.tsx';
import { CONTROLLER_PATH, phoneAddress } from './phoneAddress.ts';

export function OnScreenGamepad(pad: OnScreenControlsProps) {
    const address = phoneAddress(window.location);
    return (
        <>
            <Typography.Text type="secondary">
                {address ? <>Better on a phone: open <Typography.Text copyable>{address}</Typography.Text></> : `Better on a phone: open the panel there, then ${CONTROLLER_PATH}.`}
            </Typography.Text>
            <OnScreenControls {...pad} height="clamp(320px, 56vh, 400px)" />
        </>
    );
}
