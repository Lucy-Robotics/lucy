/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export interface ScrollEdges {
    top: boolean;
    bottom: boolean;
}

const TOLERANCE_PX = 1;

export function scrollEdges(scrollTop: number, clientHeight: number, scrollHeight: number): ScrollEdges {
    return {
        top: scrollTop > TOLERANCE_PX,
        bottom: scrollTop + clientHeight < scrollHeight - TOLERANCE_PX,
    };
}

export function sameEdges(a: ScrollEdges, b: ScrollEdges): boolean {
    return a.top === b.top && a.bottom === b.bottom;
}
