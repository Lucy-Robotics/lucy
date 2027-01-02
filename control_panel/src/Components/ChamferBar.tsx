/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/** A chamfered bar filled up to `fraction`, from 0 to 1. */
export function ChamferBar({ fraction, label, isThin = false }: { fraction: number; label: string; isThin?: boolean }) {
    const percent = Math.round(fraction * 100);
    return (
        <div className={`chamfer-box chamfer-bar${isThin ? ' thin' : ''}`} role="progressbar" aria-label={label} aria-valuenow={percent}>
            <div style={{ width: `${percent}%` }} />
        </div>
    );
}
