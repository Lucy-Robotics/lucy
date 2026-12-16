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
    joy: JoyState;
}

const sameJoy = (a: JoyState, b: JoyState) =>
    a.axes.length === b.axes.length && a.buttons.length === b.buttons.length
    && a.axes.every((value, i) => value === b.axes[i]) && a.buttons.every((value, i) => value === b.buttons[i]);

/** Polls the first gamepad paired to this computer every frame; null while there is none. */
export function useBrowserGamepad(controller: string, enabled = true): BrowserGamepad | null {
    const [pad, setPad] = useState<BrowserGamepad | null>(null);

    useEffect(() => {
        if (!enabled || typeof navigator.getGamepads !== 'function') {
            setPad(null);
            return;
        }
        let frame = 0;
        const poll = () => {
            const found = [...navigator.getGamepads()].find((gamepad) => gamepad?.connected) ?? null;
            const next = found && {
                id: found.id,
                standard: found.mapping === 'standard',
                joy: joyFromGamepad(found, controller),
            };
            setPad((current) => {
                if (!next || !current) return next;
                return current.id === next.id && sameJoy(current.joy, next.joy) ? current : next;
            });
            frame = requestAnimationFrame(poll);
        };
        poll();
        return () => cancelAnimationFrame(frame);
    }, [controller, enabled]);

    return pad;
}
