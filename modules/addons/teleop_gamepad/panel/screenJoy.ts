/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect } from 'react';
import type { JoyState } from './bindings.ts';

export interface ScreenJoy extends JoyState {
    isLifted: boolean;
}

let screenJoy: ScreenJoy | null = null;

export const readScreenJoy = () => (document.hidden ? null : screenJoy);

export function useScreenJoy(joy: ScreenJoy | null) {
    useEffect(() => { screenJoy = joy; }, [joy]);
    useEffect(() => () => { screenJoy = null; }, []);
}
