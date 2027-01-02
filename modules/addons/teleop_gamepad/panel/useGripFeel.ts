/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useRef } from 'react';
import { sendEffects, useDualSenseDevice } from './dualSenseDevice.ts';
import { vibrate } from './useBrowserGamepad.ts';

const STEPS = 10;

export function useGripFeel(): (force: number) => void {
    const { device } = useDualSenseDevice();
    const latest = useRef(device);
    latest.current = device;
    const sent = useRef<number | null>(null);
    const vibrating = useRef(false);

    const feel = useCallback((force: number) => {
        if (force || vibrating.current) vibrate(Math.ceil(force * STEPS) / STEPS);
        vibrating.current = force > 0;
        if (!latest.current || force === sent.current) return;
        sent.current = force;
        sendEffects(latest.current, { r2: force || 'free' });
    }, []);

    useEffect(() => {
        sent.current = null;
        const free = () => feel(0);
        window.addEventListener('pagehide', free);
        return () => window.removeEventListener('pagehide', free);
    }, [device, feel]);

    return feel;
}
