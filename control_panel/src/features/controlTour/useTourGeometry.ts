/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import type { TourStep } from './tourSteps.ts';
import type { Viewport } from './tourLayout.ts';
import { targetRects, tourTargets, type TargetRect } from './tourTargets.ts';

const FOLLOW_MS = 50;

interface TourGeometry {
    rects: TargetRect[];
    viewport: Viewport;
}

const measure = (step: TourStep): TourGeometry => ({
    rects: targetRects(step),
    viewport: { width: window.innerWidth, height: window.innerHeight },
});

export function useTourGeometry(step: TourStep): TourGeometry {
    const [geometry, setGeometry] = useState(() => measure(step));

    useEffect(() => {
        const follow = () => setGeometry((previous) => {
            const next = measure(step);
            return JSON.stringify(next) === JSON.stringify(previous) ? previous : next;
        });
        tourTargets(step)[0]?.scrollIntoView?.({ block: 'nearest' });
        follow();
        const timer = setInterval(follow, FOLLOW_MS);
        window.addEventListener('scroll', follow, true);
        window.addEventListener('resize', follow);
        return () => {
            clearInterval(timer);
            window.removeEventListener('scroll', follow, true);
            window.removeEventListener('resize', follow);
        };
    }, [step]);

    return geometry;
}
