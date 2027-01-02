/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef } from 'react';
import { subscribeTopic } from '../Services/ros/subscribeTopic.ts';

export function useTopic<T>(
    name: string,
    messageType: string,
    active: boolean,
    onMessage: (msg: T) => void,
    { latched = false, throttleMs = 0 }: { latched?: boolean; throttleMs?: number } = {},
) {
    const handler = useRef(onMessage);
    handler.current = onMessage;
    useEffect(() => {
        if (!active) return;
        return subscribeTopic<T>(name, messageType, (msg) => handler.current(msg), { latched, throttleMs });
    }, [name, messageType, active, latched, throttleMs]);
}
