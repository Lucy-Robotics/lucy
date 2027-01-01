/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useState } from 'react';

const SHOWN_MS = 4000;

/** The latest warning about something that just happened, shown above the 3D view for a while. */
export function useHudWarning() {
    const [shown, setShown] = useState<{ text: string } | null>(null);

    useEffect(() => {
        if (!shown) return;
        const timer = window.setTimeout(() => setShown(null), SHOWN_MS);
        return () => window.clearTimeout(timer);
    }, [shown]);

    const warn = useCallback((text: string) => setShown({ text }), []);

    return { warning: shown?.text ?? '', warn };
}
