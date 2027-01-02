/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useRef } from 'react';
import { vibrate } from './useBrowserGamepad.ts';

const LEVELS = 8;
const LIGHTEST = 0.12;
const OVERLAP = 0.25;

const strengthOf = (level: number) => (level ? LIGHTEST ** ((LEVELS - level) / (LEVELS - 1)) : 0);

export function useGripFeel(): (force: number) => void {
    const level = useRef(0);

    const feel = useCallback((force: number) => {
        const wanted = force * LEVELS;
        const isSame = force > 0 && wanted > level.current - 1 - OVERLAP && wanted < level.current + OVERLAP;
        const next = isSame ? level.current : Math.ceil(wanted);
        if (next || level.current) vibrate(strengthOf(next));
        level.current = next;
    }, []);

    useEffect(() => {
        const stop = () => feel(0);
        window.addEventListener('pagehide', stop);
        return () => window.removeEventListener('pagehide', stop);
    }, [feel]);

    return feel;
}
