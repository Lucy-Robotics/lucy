/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useRef, useState } from 'react';

export function useScrollActivity(idleMs: number) {
    const [active, setActive] = useState(false);
    const timer = useRef<number | null>(null);

    const ping = useCallback(() => {
        setActive(true);
        if (timer.current !== null) window.clearTimeout(timer.current);
        timer.current = window.setTimeout(() => setActive(false), idleMs);
    }, [idleMs]);

    useEffect(
        () => () => {
            if (timer.current !== null) window.clearTimeout(timer.current);
        },
        [],
    );

    return { active, ping };
}
