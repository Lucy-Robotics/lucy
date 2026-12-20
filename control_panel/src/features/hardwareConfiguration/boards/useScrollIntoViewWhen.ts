/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef } from 'react';

export function useScrollIntoViewWhen(active: boolean) {
    const target = useRef<HTMLDivElement>(null);
    useEffect(() => {
        if (active) target.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }, [active]);
    return target;
}
