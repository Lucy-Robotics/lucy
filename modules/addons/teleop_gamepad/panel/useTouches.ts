/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState, type PointerEvent } from 'react';
import { padFractions } from './drivePad.ts';
import { lift, NO_TOUCH, press, slide, type PadInput } from './touchJoy.ts';

const RELEASE_EVENTS = ['blur', 'resize', 'orientationchange'];

export type Turn = 0 | 90 | -90;

function position({ currentTarget, clientX, clientY }: PointerEvent, turned: Turn) {
    const { left, top, right, bottom, width, height } = currentTarget.getBoundingClientRect();
    if (turned === 90) return padFractions({ left: top, top: -right, width: height, height: width }, clientY, -clientX);
    if (turned === -90) return padFractions({ left: -bottom, top: left, width: height, height: width }, -clientY, clientX);
    return padFractions({ left, top, width, height }, clientX, clientY);
}

export type PointerHandlers = ReturnType<ReturnType<typeof useTouches>['hold']>;

export function useTouches(turned: Turn) {
    const [{ touches, isLifted }, setHeld] = useState({ touches: NO_TOUCH, isLifted: false });

    useEffect(() => {
        const release = () => setHeld((held) => (held.touches.size ? { touches: NO_TOUCH, isLifted: false } : held));
        RELEASE_EVENTS.forEach((event) => window.addEventListener(event, release));
        return () => RELEASE_EVENTS.forEach((event) => window.removeEventListener(event, release));
    }, []);

    const release = (isLifted: boolean) => ({ pointerId }: PointerEvent) =>
        setHeld((held) => (held.touches.has(pointerId) ? { touches: lift(held.touches, pointerId), isLifted } : held));
    const hold = (input: PadInput, from = 0) => ({
        onPointerDown: (event: PointerEvent) => {
            event.currentTarget.setPointerCapture?.(event.pointerId);
            const at = position(event, turned);
            setHeld((held) => ({ touches: press(held.touches, event.pointerId, input, at, from), isLifted: false }));
        },
        onPointerMove: (event: PointerEvent) => {
            const at = position(event, turned);
            setHeld((held) => ({ ...held, touches: slide(held.touches, event.pointerId, at) }));
        },
        onPointerUp: release(true),
        onPointerCancel: release(false),
        onLostPointerCapture: release(false),
    });
    return { touches, isLifted, hold };
}
