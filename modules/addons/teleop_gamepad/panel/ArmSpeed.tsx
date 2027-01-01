/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Slider, Typography } from 'antd';
import type { GamepadStatus } from './gamepadNode.ts';
import { useSpeedSlider } from './useSpeedSlider.ts';

const { Text } = Typography;
const SPEED_STEP = 5;

export function ArmSpeed({ status }: { status: GamepadStatus }) {
    const speeds = status.actions.flatMap(({ degrees_per_s, released_at }) => (released_at ? [] : Math.abs(degrees_per_s ?? 0)));
    const { slider } = useSpeedSlider(status, Math.max(...speeds), SPEED_STEP);
    return (
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 12, padding: '4px 0' }}>
            <Text strong style={{ flex: '0 0 150px' }}>Speed</Text>
            <Slider ariaLabelForHandle="Speed" style={{ width: 120, margin: '0 6px' }} min={SPEED_STEP} tooltip={{ open: false }} {...slider} />
            <Text type="secondary" style={{ whiteSpace: 'nowrap' }}>{Math.round(slider.value)} °/s</Text>
        </div>
    );
}
