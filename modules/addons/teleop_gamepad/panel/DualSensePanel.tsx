/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Button, Tooltip, Typography } from 'antd';
import { DualSenseEffects } from './DualSenseEffects.tsx';
import { DualSenseSensors } from './DualSenseSensors.tsx';
import { useDualSenseDevice } from './dualSenseDevice.ts';
import { TOOLTIP_Z_INDEX } from './tooltip.ts';

const { Text } = Typography;

export function DualSensePanel() {
    const { supported, device, connect } = useDualSenseDevice();

    if (!supported) {
        return <Text type="secondary">For the touchpad, motion and lights, open this page in Chrome or Edge on localhost or https.</Text>;
    }
    if (!device) {
        return (
            <Tooltip zIndex={TOOLTIP_Z_INDEX} title="Shows the touchpad and the motion, sets the lights and the triggers.">
                <Button style={{ alignSelf: 'flex-start' }} onClick={connect}>Connect the DualSense</Button>
            </Tooltip>
        );
    }
    return (
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '12px 24px' }}>
            <DualSenseSensors device={device} />
            <DualSenseEffects device={device} />
        </div>
    );
}
