/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect } from 'react';
import type { JoyState } from './bindings.ts';

let screenJoy: JoyState | null = null;

export const readScreenJoy = () => (document.hidden ? null : screenJoy);

export function useScreenJoy(joy: JoyState | null) {
    useEffect(() => { screenJoy = joy; }, [joy]);
    useEffect(() => () => { screenJoy = null; }, []);
}
