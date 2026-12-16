/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { DRIVE_KEYS, isTyping, rampDrive, REST, type DriveKey } from './driveKeys.ts';
import type { DriveFractions } from './panelJoy.ts';

export const STEP_MS = 20;

/** Racing-game keys captured page-wide while `enabled`; null while no drive key is held. */
export function useKeyboardDrive(enabled: boolean): DriveFractions | null {
    const [drive, setDrive] = useState<DriveFractions | null>(null);

    useEffect(() => {
        if (!enabled) return;
        const down = new Set<string>();
        let state = REST;
        let timer = 0;
        const step = () => {
            state = rampDrive(state, new Set<DriveKey>([...down].map((code) => DRIVE_KEYS[code])), STEP_MS / 1000);
            setDrive(state);
        };
        const release = () => {
            down.clear();
            state = REST;
            window.clearInterval(timer);
            timer = 0;
            setDrive(null);
        };
        const onKeyDown = (event: KeyboardEvent) => {
            if (isTyping(event.target)) return;
            if (event.code === 'Space') {
                event.preventDefault();
                release();
                return;
            }
            if (!DRIVE_KEYS[event.code]) return;
            event.preventDefault();
            // A key still down after Space or a blur stays ignored until pressed again.
            if (event.repeat) return;
            down.add(event.code);
            if (!timer) timer = window.setInterval(step, STEP_MS);
            step();
        };
        const onKeyUp = (event: KeyboardEvent) => {
            if (!down.delete(event.code)) return;
            if (down.size === 0) release();
            else step();
        };
        const onVisibility = () => document.hidden && release();
        window.addEventListener('keydown', onKeyDown);
        window.addEventListener('keyup', onKeyUp);
        window.addEventListener('blur', release);
        document.addEventListener('visibilitychange', onVisibility);
        return () => {
            window.removeEventListener('keydown', onKeyDown);
            window.removeEventListener('keyup', onKeyUp);
            window.removeEventListener('blur', release);
            document.removeEventListener('visibilitychange', onVisibility);
            release();
        };
    }, [enabled]);

    return drive;
}
