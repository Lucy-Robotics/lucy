/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef, type ReactNode } from 'react';
import { createPortal } from 'react-dom';

const ABOVE_THE_WINDOW = 1200;

export function PhoneLayer({ awake, children }: { awake: boolean; children: ReactNode }) {
    const layer = useRef<HTMLDivElement>(null);

    useEffect(() => {
        layer.current?.requestFullscreen?.({ navigationUI: 'hide' }).catch(() => {});
    }, []);

    useEffect(() => {
        if (!awake) return;
        let lock: WakeLockSentinel | null = null;
        let done = false;
        navigator.wakeLock?.request('screen').then((granted) => {
            if (done) void granted.release();
            else lock = granted;
        }, () => {});
        return () => {
            done = true;
            void lock?.release();
        };
    }, [awake]);

    return createPortal(
        <div
            ref={layer}
            role="dialog"
            aria-modal
            aria-label="On-screen gamepad"
            style={{
                position: 'fixed',
                inset: 0,
                zIndex: ABOVE_THE_WINDOW,
                boxSizing: 'border-box',
                padding: ['top', 'right', 'bottom', 'left'].map((side) => `max(8px, env(safe-area-inset-${side}))`).join(' '),
                background: 'var(--color-bg)',
                touchAction: 'none',
                overscrollBehavior: 'none',
            }}
        >
            {children}
        </div>,
        document.body,
    );
}
