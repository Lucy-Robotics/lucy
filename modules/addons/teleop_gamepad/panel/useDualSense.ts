/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect } from 'react';
import { sendEffects, useDualSenseDevice } from './dualSenseDevice.ts';
import type { Rgb } from './dualsenseReport.ts';
import { useDrivePaused } from './settingsOpen.ts';

export function useDualSense(colour: Rgb, stiffR2: boolean) {
    const { supported, device, connect } = useDualSenseDevice();
    const paused = useDrivePaused();

    useEffect(() => {
        if (device && !paused) sendEffects(device, { colour, r2: stiffR2 ? 'stiff' : 'free' });
    }, [device, paused, colour, stiffR2]);

    return { supported, connected: !!device, connect };
}
