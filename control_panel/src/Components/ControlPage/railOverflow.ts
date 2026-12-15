/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export interface OverflowGroup<T> {
    key: string;
    label: string;
    items: T[];
    pinEnd?: boolean;
}

export function splitRailOverflow<T, G extends OverflowGroup<T>>(
    groups: G[],
    capacity: number,
): { shown: G[]; hidden: T[] } {
    const total = groups.reduce((count, group) => count + group.items.length, 0);
    if (total <= capacity) return { shown: groups, hidden: [] };
    let room = Math.max(capacity - 1, 0);
    const hidden: T[] = [];
    const shown = groups
        .map((group) => {
            const kept = group.items.slice(0, room);
            room -= kept.length;
            hidden.push(...group.items.slice(kept.length));
            return { ...group, items: kept };
        })
        .filter((group) => group.items.length > 0);
    return { shown, hidden };
}
