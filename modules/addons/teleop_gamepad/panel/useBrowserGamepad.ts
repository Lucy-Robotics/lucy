/*
 * Copyright 2026-2027 Lucy Robotics Team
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

const EFFECT_MS = 5000;
const RENEW_MS = 4000;
let playing = { strength: 0, since: 0 };

export function vibrate(strength: number) {
    const now = performance.now();
    if (strength === playing.strength && (!strength || now - playing.since < RENEW_MS)) return;
    playing = { strength, since: now };
    const actuator = firstGamepad()?.vibrationActuator;
    actuator?.reset?.().catch(() => {});
    if (strength) actuator?.playEffect('dual-rumble', { duration: EFFECT_MS, strongMagnitude: strength, weakMagnitude: strength }).catch(() => {});
}

const sameJoy = (a: JoyState, b: JoyState) =>
    a.axes.length === b.axes.length && a.buttons.length === b.buttons.length
    && a.axes.every((value, i) => value === b.axes[i]) && a.buttons.every((value, i) => value === b.buttons[i]);

export function readBrowserGamepad(): BrowserGamepad | null {
    const found = typeof navigator.getGamepads === 'function' ? firstGamepad() : null;
    return found && {
        id: found.id,
        standard: found.mapping === 'standard',
        canVibrate: !!found.vibrationActuator,
        joy: joyFromGamepad(found),
    };
}

/** Polls the first gamepad paired to this computer every frame; null while there is none. */
export function useBrowserGamepad(): BrowserGamepad | null {
    const [pad, setPad] = useState(readBrowserGamepad);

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
