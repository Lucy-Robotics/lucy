/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import { Button, Typography } from 'antd';
import { DualSenseEffects } from './DualSenseEffects.tsx';
import { DualSenseSensors } from './DualSenseSensors.tsx';
import { useDualSenseDevice } from './dualSenseDevice.ts';

const { Text } = Typography;

export function DualSensePanel() {
    const { supported, device, connect } = useDualSenseDevice();
    const [failed, setFailed] = useState(false);

    if (!supported) {
        return <Text type="secondary">For the touchpad, motion and lights, open this page in Chrome or Edge on localhost or https.</Text>;
    }
    if (!device) {
        return (
            <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '4px 12px' }}>
                <Button type="primary" onClick={async () => setFailed(await connect() === false)}>Connect the DualSense</Button>
                <Text role="status" type={failed ? 'danger' : undefined}>
                    {failed ? 'Not connected: another program may be using it' : 'Touchpad, motion, lights and triggers'}
                </Text>
            </div>
        );
    }
    return (
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '12px 24px' }}>
            <DualSenseSensors device={device} />
            <DualSenseEffects device={device} />
        </div>
    );
}
