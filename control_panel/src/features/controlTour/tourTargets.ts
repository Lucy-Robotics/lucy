/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { TourStep } from './tourSteps.ts';

export interface TargetRect {
    left: number;
    top: number;
    right: number;
    bottom: number;
}

const first = (selector: string) => [...document.querySelectorAll<HTMLElement>(selector)].slice(0, 1);

const TARGETS: Record<TourStep, () => HTMLElement[]> = {
    robot: () => [...document.querySelectorAll<HTMLElement>('.viewer-toolbar-menus .robot-menu-btn')],
    control: () => first('.control-toggle'),
    move: () => [...first('.joint-control-card'), ...first('.control-toggle'), ...first('.robot-view')],
    release: () => first('.control-toggle'),
    'switch-backend': () => first('.viewer-toolbar-menus [aria-label^="Backend: "]'),
    'switch-robot': () => first('.viewer-toolbar-menus [aria-label^="Robot: "]'),
    done: () => [],
};

export const tourTargets = (step: TourStep) => TARGETS[step]();

export function targetRects(step: TourStep): TargetRect[] {
    return tourTargets(step).map((element) => {
        const { left, top, right, bottom } = element.getBoundingClientRect();
        return { left, top, right, bottom };
    });
}
