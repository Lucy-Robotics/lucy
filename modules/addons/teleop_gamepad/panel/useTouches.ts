/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState, type PointerEvent } from 'react';
import { padFractions } from './drivePad.ts';
import { lift, NO_TOUCH, press, slide, type PadInput } from './touchJoy.ts';

const RELEASE_EVENTS = ['blur', 'resize', 'orientationchange'];

const FULL_PULL_PX = 100;

function position({ currentTarget, clientX, clientY }: PointerEvent, input: PadInput, sideways: boolean) {
    const { left, top, right, width, height } = currentTarget.getBoundingClientRect();
    const [rect, x, y] = sideways
        ? [{ left: top, top: -right, width: height, height: width }, clientY, -clientX]
        : [{ left, top, width, height }, clientX, clientY];
    return 'trigger' in input ? { throttle: (rect.top - y) / FULL_PULL_PX, steering: 0 } : padFractions(rect, x, y);
}

export type PointerHandlers = ReturnType<ReturnType<typeof useTouches>['hold']>;

export function useTouches(sideways: boolean) {
    const [touches, setTouches] = useState(NO_TOUCH);

    useEffect(() => {
        const release = () => setTouches(NO_TOUCH);
        RELEASE_EVENTS.forEach((event) => window.addEventListener(event, release));
        return () => RELEASE_EVENTS.forEach((event) => window.removeEventListener(event, release));
    }, []);

    const release = ({ pointerId }: PointerEvent) => setTouches((current) => lift(current, pointerId));
    const hold = (input: PadInput, from = 0) => ({
        onPointerDown: (event: PointerEvent) => {
            event.currentTarget.setPointerCapture?.(event.pointerId);
            const at = position(event, input, sideways);
            setTouches((current) => press(current, event.pointerId, input, at, from));
        },
        onPointerMove: (event: PointerEvent) => {
            const at = position(event, input, sideways);
            setTouches((current) => slide(current, event.pointerId, at));
        },
        onPointerUp: release,
        onPointerCancel: release,
        onLostPointerCapture: release,
    });
    return { touches, hold };
}
