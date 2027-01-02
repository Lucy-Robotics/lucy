/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { capturedInput, isAxisAction, type Action, type JoyState } from './bindings.ts';

export const CAPTURE_TIMEOUT_MS = 5000;

/** Waits for the next button press (or axis move, for an axis action) on the gamepad. Esc cancels. */
export function useBindingCapture(joy: JoyState | null, onCapture: (action: Action, index: number) => void) {
    const [capturing, setCapturing] = useState<Action | null>(null);
    const baseline = useRef<JoyState | null>(null);
    const handler = useRef(onCapture);
    handler.current = onCapture;

    const cancel = useCallback(() => setCapturing(null), []);
    const start = useCallback((action: Action) => {
        baseline.current = joy;
        setCapturing(action);
    }, [joy]);

    useEffect(() => {
        if (!capturing || !joy) return;
        // Without a message before the capture, the first one is the rest state: triggers rest at 1.
        if (!baseline.current) {
            baseline.current = joy;
            return;
        }
        const index = capturedInput(isAxisAction(capturing) ? 'axis' : 'button', baseline.current, joy);
        if (index === null) return;
        setCapturing(null);
        handler.current(capturing, index);
    }, [capturing, joy]);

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
