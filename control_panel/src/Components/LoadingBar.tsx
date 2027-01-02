/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/** A thin bar filled up to `progress`, from 0 to 1. At 0 it slides: how far it is is not known. */
export function LoadingBar({ progress }: { progress: number }) {
    const indeterminate = progress <= 0;
    return (
        <div style={{ position: 'relative', height: 3, background: 'var(--color-secondary)', overflow: 'hidden' }}>
            <div
                style={{
                    position: 'absolute',
                    top: 0,
                    bottom: 0,
                    background: 'var(--color-highlight-fill, var(--color-highlight))',
                    ...(indeterminate
                        ? { width: '40%', animation: 'loadingBarSlide 1.1s ease-in-out infinite' }
                        : { left: 0, width: `${Math.round(progress * 100)}%`, transition: 'width 0.2s ease' }),
                }}
            />
            <style>{'@keyframes loadingBarSlide { 0% { left: -40%; } 100% { left: 100%; } }'}</style>
        </div>
    );
}
