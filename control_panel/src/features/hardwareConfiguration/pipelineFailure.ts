/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export function formatPipelineFailure(res: {
    message?: string;
    errors?: string[];
    boards_flashed?: string[];
}): string {
    const bits: string[] = [];
    const push = (raw: string) => {
        const t = raw.trim();
        if (!t) return;
        if (t.startsWith('{')) {
            try {
                const j = JSON.parse(t) as { message?: string };
                if (typeof j.message === 'string' && j.message.trim()) {
                    bits.push(j.message.trim());
                    return;
                }
            } catch {
                /* keep raw */
            }
        }
        bits.push(t);
    };
    if (res.message) push(res.message);
    for (const e of res.errors ?? []) push(e);
    const unique: string[] = [];
    for (const b of bits) {
        if (!unique.includes(b)) unique.push(b);
    }
    const failure = unique.join('\n') || 'Configure pipeline failed';
    const flashed = res.boards_flashed ?? [];
    return flashed.length > 0 ? `${failure}\nConfirmed flashed: ${flashed.join(', ')}` : failure;
}
