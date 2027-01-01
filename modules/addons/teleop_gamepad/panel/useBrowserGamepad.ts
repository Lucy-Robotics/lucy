/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import type { JoyState } from './bindings.ts';
import { joyFromGamepad } from './joyFromGamepad.ts';

export interface BrowserGamepad {
    id: string;
    standard: boolean;
    canVibrate: boolean;
    joy: JoyState;
}

const firstGamepad = () => [...(navigator.getGamepads?.() ?? [])].find((gamepad) => gamepad?.connected) ?? null;

export function vibrate(strength = 1, duration = 500) {
    firstGamepad()?.vibrationActuator?.playEffect('dual-rumble', { duration, strongMagnitude: strength, weakMagnitude: strength }).catch(() => {});
}

const sameJoy = (a: JoyState, b: JoyState) =>
    a.axes.length === b.axes.length && a.buttons.length === b.buttons.length
    && a.axes.every((value, i) => value === b.axes[i]) && a.buttons.every((value, i) => value === b.buttons[i]);

export function readBrowserGamepad(): BrowserGamepad | null {
    const found = firstGamepad();
    return found && {
        id: found.id,
        standard: found.mapping === 'standard',
        canVibrate: !!found.vibrationActuator,
        joy: joyFromGamepad(found),
    };
}

/** Polls the first gamepad paired to this computer every frame; null while there is none. */
export function useBrowserGamepad(): BrowserGamepad | null {
    const [pad, setPad] = useState<BrowserGamepad | null>(null);

    useEffect(() => {
        if (typeof navigator.getGamepads !== 'function') return;
        let frame = 0;
        const poll = () => {
            const next = readBrowserGamepad();
            setPad((current) => {
                if (!next || !current) return next;
                return current.id === next.id && sameJoy(current.joy, next.joy) ? current : next;
            });
            frame = requestAnimationFrame(poll);
        };
        poll();
        return () => cancelAnimationFrame(frame);
    }, []);

    return pad;
}
