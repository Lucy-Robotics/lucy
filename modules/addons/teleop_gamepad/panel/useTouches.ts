/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState, type PointerEvent } from 'react';
import { padFractions } from './drivePad.ts';
import { lift, NO_TOUCH, press, slide, type PadInput } from './touchJoy.ts';

const RELEASE_EVENTS = ['blur', 'resize', 'orientationchange'];

const position = (event: PointerEvent) =>
    padFractions(event.currentTarget.getBoundingClientRect(), event.clientX, event.clientY);

export type PointerHandlers = ReturnType<ReturnType<typeof useTouches>['hold']>;

export function useTouches() {
    const [touches, setTouches] = useState(NO_TOUCH);

    useEffect(() => {
        const release = () => setTouches(NO_TOUCH);
        RELEASE_EVENTS.forEach((event) => window.addEventListener(event, release));
        return () => RELEASE_EVENTS.forEach((event) => window.removeEventListener(event, release));
    }, []);

    const release = ({ pointerId }: PointerEvent) => setTouches((current) => lift(current, pointerId));
    const hold = (input: PadInput) => ({
        onPointerDown: (event: PointerEvent) => {
            event.currentTarget.setPointerCapture?.(event.pointerId);
            const at = position(event);
            setTouches((current) => press(current, event.pointerId, input, at));
        },
        onPointerMove: (event: PointerEvent) => {
            const at = position(event);
            setTouches((current) => slide(current, event.pointerId, at));
        },
        onPointerUp: release,
        onPointerCancel: release,
        onLostPointerCapture: release,
    });
    return { touches, hold };
}
