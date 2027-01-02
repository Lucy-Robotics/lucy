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
            const at = position(event);
            setHeld((held) => ({ touches: press(held.touches, event.pointerId, input, at, from), isLifted: false }));
        },
        onPointerMove: (event: PointerEvent) => {
            const at = position(event);
            setHeld((held) => ({ ...held, touches: slide(held.touches, event.pointerId, at) }));
        },
        onPointerUp: release(true),
        onPointerCancel: release(false),
        onLostPointerCapture: release(false),
    });
    return { touches, isLifted, hold };
}
