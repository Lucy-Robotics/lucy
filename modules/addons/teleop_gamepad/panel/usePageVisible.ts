/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';

/** False while the tab is hidden: drive input stops then. The keyboard also releases on blur by itself. */
export function usePageVisible(): boolean {
    const [visible, setVisible] = useState(() => !document.hidden);
    useEffect(() => {
        const onVisibility = () => setVisible(!document.hidden);
        document.addEventListener('visibilitychange', onVisibility);
        return () => document.removeEventListener('visibilitychange', onVisibility);
    }, []);
    return visible;
}
