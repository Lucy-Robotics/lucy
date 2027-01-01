/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Slider, Typography } from 'antd';
import type { GamepadStatus } from './gamepadNode.ts';
import { useSpeedSlider } from './useSpeedSlider.ts';

const { Text } = Typography;

export function ArmSpeed({ status }: { status: GamepadStatus }) {
    const isStraight = status.actions.some(({ along }) => along);
    const unit = isStraight ? 'mm/s' : '°/s';
    const step = isStraight ? 15 : 5;
    const speeds = status.actions.flatMap(({ mm_per_s, degrees_per_s, released_at }) =>
        (released_at ? [] : Math.abs((isStraight ? mm_per_s : degrees_per_s) ?? 0)));
    const { slider } = useSpeedSlider(status, Math.max(...speeds), step);
    return (
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 12, padding: '4px 0' }}>
            <Text strong style={{ flex: '0 0 150px' }}>Speed</Text>
            <Slider ariaLabelForHandle="Speed" style={{ width: 120, margin: '0 6px' }} min={step} tooltip={{ open: false }} {...slider} />
            <Text type="secondary" style={{ whiteSpace: 'nowrap' }}>{Math.round(slider.value)} {unit}</Text>
        </div>
    );
}
