/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect } from 'react';
import { useDrivePaused } from '../settingsOpen.ts';
import type { HidDevice } from './dualSenseDevice.ts';
import { sendEffects } from './sendEffects.ts';

export function StiffR2({ device, stiff }: { device: HidDevice; stiff: boolean }) {
    const paused = useDrivePaused();
    const isStiff = stiff && !paused;

    useEffect(() => {
        sendEffects(device, { r2: isStiff ? 'stiff' : 'free' });
    }, [device, isStiff]);
    useEffect(() => {
        const free = () => sendEffects(device, { r2: 'free' });
        window.addEventListener('pagehide', free);
        return () => {
            window.removeEventListener('pagehide', free);
            free();
        };
    }, [device]);

    return null;
}
