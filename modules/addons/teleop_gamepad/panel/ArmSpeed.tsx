/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Slider, Typography } from 'antd';
import { CONTROL_OFF_HINT, ReadOnlyHint } from '@panel/Components/ControlPage/ReadOnlyHint.tsx';
import type { GamepadStatus } from './gamepadNode.ts';
import { useSpeedSlider } from './useSpeedSlider.ts';

const { Text } = Typography;

export function ArmSpeed({ status, isSending }: { status: GamepadStatus; isSending: boolean }) {
    const isStraight = status.actions.some(({ along }) => along);
    const unit = isStraight ? 'mm/s' : '°/s';
    const step = isStraight ? 15 : 5;
    const speeds = status.actions.map(({ mm_per_s, degrees_per_s }) => Math.abs((isStraight ? mm_per_s : degrees_per_s) ?? 0));
    const { slider } = useSpeedSlider(status, Math.max(...speeds), step);
    return (
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 12, padding: '3px 0' }}>
            <Text strong style={{ flex: '0 0 136px' }}>Speed</Text>
            <ReadOnlyHint reason={isSending ? undefined : CONTROL_OFF_HINT}>
                <Slider ariaLabelForHandle="Speed" style={{ width: 120, margin: '0 6px' }} min={step} disabled={!isSending} tooltip={{ open: false }} {...slider} />
            </ReadOnlyHint>
            <Text type="secondary" style={{ whiteSpace: 'nowrap' }}>{Math.round(slider.value)} {unit}</Text>
        </div>
    );
}
