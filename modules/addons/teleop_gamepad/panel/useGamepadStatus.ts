/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { useTopic } from '@panel/hooks/useTopic.ts';
import { STATUS_TOPIC, type GamepadStatus } from './gamepadNode.ts';

let latest: GamepadStatus | null = null;
let readers = 0;

/** Later readers start from the last status: lucy_api replays it only to the first subscriber of a connection. */
export function useGamepadStatus(): GamepadStatus | null {
    const [status, setStatus] = useState(latest);

    useEffect(() => {
        readers += 1;
        return () => {
            readers -= 1;
            if (readers === 0) latest = null;
        };
    }, []);

    useTopic<{ data: string }>(STATUS_TOPIC, 'std_msgs/msg/String', true, (msg) => {
        try {
            latest = JSON.parse(msg.data) as GamepadStatus;
        } catch {
            latest = null;
        }
        setStatus(latest);
    }, { latched: true });

    return status;
}
