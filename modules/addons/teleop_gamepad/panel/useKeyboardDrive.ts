/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { DRIVE_KEYS, isShortcut, isTyping, rampDrive, REST, type DriveKey } from './driveKeys.ts';
import type { DriveFractions } from './panelJoy.ts';

export const STEP_MS = 20;

/** Racing-game keys captured page-wide while `live`, else only noted in `tried`; `drive` is null while no drive key is held. */
export function useKeyboardDrive(live: boolean) {
    const [drive, setDrive] = useState<DriveFractions | null>(null);
    const [held, setHeld] = useState<ReadonlySet<DriveKey>>(new Set());
    const [tried, setTried] = useState(false);

    useEffect(() => {
        if (live) return;
        const down = new Set<string>();
        const release = () => {
            down.clear();
            setTried(false);
        };
        const onKeyDown = (event: KeyboardEvent) => {
            if (isTyping(event.target)) return;
            if (isShortcut(event)) {
                release();
                return;
            }
            if (!DRIVE_KEYS[event.code]) return;
            down.add(event.code);
            setTried(true);
        };
        const onKeyUp = (event: KeyboardEvent) => down.delete(event.code) && down.size === 0 && release();
        window.addEventListener('keydown', onKeyDown);
        window.addEventListener('keyup', onKeyUp, { capture: true });
        window.addEventListener('blur', release);
        return () => {
            window.removeEventListener('keydown', onKeyDown);
            window.removeEventListener('keyup', onKeyUp, { capture: true });
            window.removeEventListener('blur', release);
            release();
        };
    }, [live]);

    useEffect(() => {
        if (!live) return;
        const down = new Set<string>();
        let state = REST;
        let timer = 0;
        const step = () => {
            const keys = new Set<DriveKey>([...down].map((code) => DRIVE_KEYS[code]));
            state = rampDrive(state, keys, STEP_MS / 1000);
            setDrive(state);
            setHeld(keys);
        };
        const release = () => {
            down.clear();
            state = REST;
            window.clearInterval(timer);
            timer = 0;
            setDrive(null);
            setHeld(new Set());
        };
        const onKeyDown = (event: KeyboardEvent) => {
            if (isTyping(event.target)) return;
            if (isShortcut(event)) {
                release();
                return;
            }
            if (event.code === 'Space') {
                event.preventDefault();
                release();
                return;
            }
            if (!DRIVE_KEYS[event.code] || event.defaultPrevented) return;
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
        const onKeyDownWhileDriving = (event: KeyboardEvent) => {
            if (down.size === 0) return;
            if (event.metaKey || event.ctrlKey || event.altKey) {
                release();
                return;
            }
            if (event.code === 'Space') release();
            else if (!DRIVE_KEYS[event.code]) return;
            else if (!event.repeat) {
                down.add(event.code);
                step();
            }
            event.preventDefault();
            event.stopPropagation();
        };
        const onVisibility = () => document.hidden && release();
        window.addEventListener('keydown', onKeyDownWhileDriving, { capture: true });
        window.addEventListener('keydown', onKeyDown);
        window.addEventListener('keyup', onKeyUp, { capture: true });
        window.addEventListener('blur', release);
        document.addEventListener('visibilitychange', onVisibility);
        return () => {
            window.removeEventListener('keydown', onKeyDownWhileDriving, { capture: true });
            window.removeEventListener('keydown', onKeyDown);
            window.removeEventListener('keyup', onKeyUp, { capture: true });
            window.removeEventListener('blur', release);
            document.removeEventListener('visibilitychange', onVisibility);
            release();
        };
    }, [live]);

    return { drive, held, tried };
}
