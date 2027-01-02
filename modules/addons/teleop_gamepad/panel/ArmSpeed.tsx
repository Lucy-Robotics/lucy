/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Slider, Typography } from 'antd';
import { CONTROL_OFF_HINT, ReadOnlyHint } from '@panel/Components/ControlPage/ReadOnlyHint.tsx';
import type { GamepadStatus } from './gamepadNode.ts';
import { useSpeedSlider } from './useSpeedSlider.ts';

const { Text } = Typography;
const SPEED_STEP = 5;

export function ArmSpeed({ status, isSending }: { status: GamepadStatus; isSending: boolean }) {
    const speeds = status.actions.map(({ degrees_per_s = 0 }) => Math.abs(degrees_per_s));
    const { slider } = useSpeedSlider(status, Math.max(...speeds), SPEED_STEP);
    return (
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 12, padding: '3px 0' }}>
            <Text strong style={{ flex: '0 0 136px' }}>Speed</Text>
            <ReadOnlyHint reason={isSending ? undefined : CONTROL_OFF_HINT}>
                <Slider ariaLabelForHandle="Speed" style={{ width: 120, margin: '0 6px' }} min={SPEED_STEP} disabled={!isSending} tooltip={{ open: false }} {...slider} />
            </ReadOnlyHint>
            <Text type="secondary" style={{ whiteSpace: 'nowrap' }}>{Math.round(slider.value)} °/s</Text>
        </div>
    );
}
