/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';

/** False while the tab is hidden or the window lost focus: drive input stops then. */
export function usePageActive(): boolean {
    const [active, setActive] = useState(() => !document.hidden);
    useEffect(() => {
        const update = (focused: boolean) => () => setActive(focused && !document.hidden);
        const onFocus = update(true);
        const onBlur = update(false);
        const onVisibility = () => setActive(!document.hidden);
        window.addEventListener('focus', onFocus);
        window.addEventListener('blur', onBlur);
        document.addEventListener('visibilitychange', onVisibility);
        return () => {
            window.removeEventListener('focus', onFocus);
            window.removeEventListener('blur', onBlur);
            document.removeEventListener('visibilitychange', onVisibility);
        };
    }, []);
    return active;
}
