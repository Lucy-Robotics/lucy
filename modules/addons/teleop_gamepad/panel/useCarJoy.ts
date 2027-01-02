/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { useTopic } from '@panel/hooks/useTopic.ts';
import type { JoyState } from './bindings.ts';
import { JOY_TOPIC } from './gamepadNode.ts';

const JOY_THROTTLE_MS = 50;
export const UNPLUGGED_WHEN_SILENT_MS = 1000;
let last: JoyState | false | null = null;
let readers = 0;

export function useCarJoy(active: boolean): JoyState | false | null {
    const [joy, setJoy] = useState(last);

    useTopic<JoyState>(JOY_TOPIC, 'sensor_msgs/msg/Joy', active, ({ axes, buttons }) => {
        last = { axes, buttons };
        setJoy(last);
    }, { throttleMs: JOY_THROTTLE_MS });
    useEffect(() => {
        const timer = setTimeout(() => {
            last = false;
            setJoy(last);
        }, UNPLUGGED_WHEN_SILENT_MS);
        return () => clearTimeout(timer);
    }, [joy]);
    useEffect(() => {
        readers += 1;
        return () => {
            readers -= 1;
            if (!readers) last = null;
        };
    }, []);

    return joy;
}
