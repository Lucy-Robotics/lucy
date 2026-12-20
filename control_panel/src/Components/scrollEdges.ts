/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export interface ScrollEdges {
    top: boolean;
    bottom: boolean;
}

export interface Span {
    top: number;
    bottom: number;
}

const TOLERANCE_PX = 1;

export function hiddenEdges(element: Span, view: Span): ScrollEdges {
    return {
        top: element.top < view.top - TOLERANCE_PX,
        bottom: element.bottom > view.bottom + TOLERANCE_PX,
    };
}

export function sameEdges(a: ScrollEdges, b: ScrollEdges): boolean {
    return a.top === b.top && a.bottom === b.bottom;
}

export function viewTopOffset(hasScrollParent: boolean, headerHeight: number): number {
    return hasScrollParent ? 0 : headerHeight;
}

export function scrollParent(element: HTMLElement): HTMLElement | null {
    for (let node = element.parentElement; node; node = node.parentElement) {
        const overflow = getComputedStyle(node).overflowY;
        if (overflow === 'auto' || overflow === 'scroll') return node;
    }
    return null;
}

export function viewSpan(parent: HTMLElement | null, topOffset: number): Span {
    if (!parent) return { top: topOffset, bottom: window.innerHeight };
    const rect = parent.getBoundingClientRect();
    return { top: rect.top + topOffset, bottom: rect.bottom };
}
