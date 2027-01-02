/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect } from 'react';
import { useDrivePaused } from '../settingsOpen.ts';
import type { HidDevice } from './dualSenseDevice.ts';
import { sendEffects } from './sendEffects.ts';

export function StiffR2({ device, stiff }: { device: HidDevice; stiff: boolean }) {
    const paused = useDrivePaused();

    useEffect(() => {
        if (!paused) sendEffects(device, { r2: stiff ? 'stiff' : 'free' });
    }, [device, paused, stiff]);

    return null;
}
