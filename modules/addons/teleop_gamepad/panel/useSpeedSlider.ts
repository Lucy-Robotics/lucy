/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { setSpeedScale, type GamepadStatus } from './gamepadNode.ts';

export function useSpeedSlider(status: GamepadStatus | null, topSpeed: number, step: number) {
    const [draft, setDraft] = useState<number | null>(null);
    const speed = topSpeed * (status?.speed_scale ?? 1);

    useEffect(() => {
        if (!status) return;
        setDraft((current) => (current !== null && Math.abs(speed - current) < step / 2 ? null : current));
    }, [status, speed, step]);

    return {
        speed,
        slider: {
            max: topSpeed,
            step,
            value: draft ?? speed,
            onChange: setDraft,
            onChangeComplete: (value: number) => setSpeedScale(value / topSpeed, () => setDraft(null)),
        },
    };
}
