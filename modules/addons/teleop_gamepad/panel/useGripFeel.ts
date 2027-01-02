/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useRef } from 'react';
import { vibrate } from './useBrowserGamepad.ts';

const STEPS = 10;

export function useGripFeel(): (force: number) => void {
    const vibrating = useRef(false);

    const feel = useCallback((force: number) => {
        if (force || vibrating.current) vibrate(Math.ceil(force * STEPS) / STEPS);
        vibrating.current = force > 0;
    }, []);

    useEffect(() => {
        const stop = () => feel(0);
        window.addEventListener('pagehide', stop);
        return () => window.removeEventListener('pagehide', stop);
    }, [feel]);

    return feel;
}
