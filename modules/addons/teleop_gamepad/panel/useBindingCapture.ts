/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { capturedInput, isAxisAction, type Action, type JoyState } from './bindings.ts';
import type { GamepadSource } from './gamepadSource.ts';

export const CAPTURE_TIMEOUT_MS = 5000;

/** Waits for the next button press (or axis move, for an axis action) on the gamepad. Esc cancels. */
export function useBindingCapture(joy: JoyState | null, source: GamepadSource, onCapture: (action: Action, index: number) => void) {
    const [capturing, setCapturing] = useState<Action | null>(null);
    const baseline = useRef<{ joy: JoyState; source: GamepadSource } | null>(null);
    const handler = useRef(onCapture);
    handler.current = onCapture;

    const cancel = useCallback(() => setCapturing(null), []);
    const start = useCallback((action: Action) => {
        baseline.current = joy && { joy, source };
        setCapturing(action);
    }, [joy, source]);

    useEffect(() => {
        if (!capturing || !joy) return;
        // Without a message before the capture, the first one is the rest state: triggers rest at 1.
        if (baseline.current?.source !== source) {
            baseline.current = { joy, source };
            return;
        }
        const index = capturedInput(isAxisAction(capturing) ? 'axis' : 'button', baseline.current.joy, joy);
        if (index === null) return;
        setCapturing(null);
        handler.current(capturing, index);
    }, [capturing, joy, source]);

    useEffect(() => {
        if (!capturing) return;
        const onKey = (event: KeyboardEvent) => event.key === 'Escape' && cancel();
        const timer = setTimeout(cancel, CAPTURE_TIMEOUT_MS);
        window.addEventListener('keydown', onKey);
        return () => {
            clearTimeout(timer);
            window.removeEventListener('keydown', onKey);
        };
    }, [capturing, cancel]);

    return { capturing, start, cancel };
}
