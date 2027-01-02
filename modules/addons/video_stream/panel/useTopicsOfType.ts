/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { RosService } from '@panel/Services/ros/ros.service.ts';

const POLL_INTERVAL_MS = 5000;
const NONE: string[] = [];

export function useTopicsOfType(type: string, enabled: boolean): string[] {
    const [topics, setTopics] = useState<string[]>(NONE);

    useEffect(() => {
        if (!enabled) {
            setTopics(NONE);
            return;
        }
        let cancelled = false;
        const keep = (found: string[]) => {
            if (!cancelled) setTopics((known) => (known.join('|') === found.join('|') ? known : found));
        };
        const refresh = () => {
            RosService.getInstance().getTopicsForType(type).then(keep, () => keep(NONE));
        };
        refresh();
        const timer = setInterval(refresh, POLL_INTERVAL_MS);
        return () => {
            cancelled = true;
            clearInterval(timer);
        };
    }, [type, enabled]);

    return topics;
}
