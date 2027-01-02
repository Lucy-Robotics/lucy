/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useSyncExternalStore } from 'react';
import type { HidDevice } from './dualSenseDevice.ts';
import type { Rgb } from './dualsenseReport.ts';
import { sendEffects } from './sendEffects.ts';

const CONNECTED: Rgb = [0, 0, 255];
const IN_CONTROL: Rgb = [0, 255, 65];
const OTHER_WRITERS_DONE_MS = 12_000;

let state = CONNECTED;
let picked: Rgb | null = null;
const listeners = new Set<() => void>();
const light = () => picked ?? state;
const tellListeners = () => listeners.forEach((listener) => listener());

function subscribe(listener: () => void) {
    listeners.add(listener);
    return () => { listeners.delete(listener); };
}

export function pickLight(colour: Rgb | null) {
    picked = colour;
    tellListeners();
}

export const useLight = () => useSyncExternalStore(subscribe, light);

export function ControlLight({ device, inControl }: { device: HidDevice; inControl: boolean }) {
    useEffect(() => {
        state = inControl ? IN_CONTROL : CONNECTED;
        tellListeners();
    }, [inControl]);
    useEffect(() => {
        let late: ReturnType<typeof setTimeout>;
        const show = () => sendEffects(device, { colour: light() });
        const showAgain = () => { if (!document.hidden) show(); };
        const change = () => {
            show();
            clearTimeout(late);
            late = setTimeout(showAgain, OTHER_WRITERS_DONE_MS);
        };
        const leave = () => sendEffects(device, { colour: CONNECTED });
        change();
        const unsubscribe = subscribe(change);
        document.addEventListener('visibilitychange', showAgain);
        window.addEventListener('pagehide', leave);
        return () => {
            clearTimeout(late);
            unsubscribe();
            document.removeEventListener('visibilitychange', showAgain);
            window.removeEventListener('pagehide', leave);
            leave();
        };
    }, [device]);

    return null;
}
