/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useLayoutEffect, useRef } from 'react';
import { switchRingFrames } from '../../Utils/switchRingFrames.ts';

const LOOP_MS = 1800;

/** The green outline running around the menu button of the robot or backend being started. */
export const SwitchRing = () => {
    const ringRef = useRef<HTMLSpanElement>(null);
    const tailRef = useRef<HTMLSpanElement>(null);
    const headRef = useRef<HTMLSpanElement>(null);

    useLayoutEffect(() => {
        const [ring, tail, head] = [ringRef.current, tailRef.current, headRef.current];
        if (!ring || !tail?.animate || !head) return;
        if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
        const { offsetWidth: width, offsetHeight: height } = ring;
        ring.style.setProperty('--reach', `${Math.ceil(Math.hypot(width, height) / 2)}px`);
        const frames = switchRingFrames(width, height);
        const loop = { duration: LOOP_MS, iterations: Infinity };
        const animations = [tail.animate(frames.tail, loop), head.animate(frames.head, loop)];
        return () => animations.forEach((animation) => animation.cancel());
    }, []);

    return (
        <span className="switch-ring" aria-hidden ref={ringRef}>
            <span className="switch-ring-tail" ref={tailRef}>
                <span className="switch-ring-head" ref={headRef} />
            </span>
        </span>
    );
};
