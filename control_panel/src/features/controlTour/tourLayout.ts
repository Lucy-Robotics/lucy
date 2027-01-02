/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { CSSProperties } from 'react';
import { isSwitchStep, type TourStep } from './tourSteps.ts';
import type { TargetRect } from './tourTargets.ts';

export interface Viewport {
    width: number;
    height: number;
}

const HOLE_MARGIN = 6;
const HOLE_CHAMFER = 12;
const GAP = 24;
const OPEN_MENU_GAP = 96;
const EDGE = 16;
const DIALOG_WIDTH = 420;
const DIALOG_ROOM = 200;
const RAIL_HEIGHT = 'var(--mobile-nav-height, 0px)';

export function backdropPath(rects: TargetRect[], { width, height }: Viewport): string {
    const holes = rects.map((rect) => {
        const [left, top] = [rect.left - HOLE_MARGIN, rect.top - HOLE_MARGIN];
        const [right, bottom] = [rect.right + HOLE_MARGIN, rect.bottom + HOLE_MARGIN];
        return `M${left} ${top}H${right - HOLE_CHAMFER}L${right} ${top + HOLE_CHAMFER}V${bottom}H${left + HOLE_CHAMFER}L${left} ${bottom - HOLE_CHAMFER}Z`;
    });
    return `path(evenodd, "M0 0H${width}V${height}H0Z${holes.join('')}")`;
}

const pointsAtControl = (step: TourStep) => step === 'control' || step === 'release';

function phonePosition(step: TourStep, rects: TargetRect[], { height }: Viewport): CSSProperties {
    const sides = { left: EDGE, right: EDGE };
    const [target] = rects;
    if (pointsAtControl(step) && target && target.bottom + GAP + DIALOG_ROOM < height) return { ...sides, top: target.bottom + GAP };
    const isTargetLow = target !== undefined && target.bottom > height - DIALOG_ROOM - EDGE && target.top + target.bottom > height;
    return isTargetLow ? { ...sides, top: EDGE } : { ...sides, bottom: `calc(${RAIL_HEIGHT} + ${EDGE}px)` };
}

export function dialogPosition(step: TourStep, rects: TargetRect[], viewport: Viewport, isPhone: boolean): CSSProperties {
    if (isPhone) return phonePosition(step, rects, viewport);
    const [target] = rects;
    if (step === 'robot' && target && target.top > DIALOG_ROOM + GAP) {
        const right = Math.max(...rects.map((rect) => rect.right));
        return { width: DIALOG_WIDTH, left: (target.left + right) / 2, top: target.top - GAP, transform: 'translate(-50%, -100%)' };
    }
    if (pointsAtControl(step) && target && target.left > DIALOG_WIDTH + GAP + EDGE) {
        return { width: DIALOG_WIDTH, left: target.left - GAP, top: target.top, transform: 'translateX(-100%)' };
    }
    if (isSwitchStep(step) && target && target.right + OPEN_MENU_GAP + DIALOG_WIDTH + EDGE < viewport.width) {
        return { width: DIALOG_WIDTH, left: target.right + OPEN_MENU_GAP, top: target.top };
    }
    if (step === 'move' && target && target.bottom + GAP + DIALOG_ROOM < viewport.height) {
        return { width: Math.min(DIALOG_WIDTH, target.right - target.left), left: target.left, top: target.bottom + GAP };
    }
    return { width: DIALOG_WIDTH, left: '50%', top: '50%', transform: 'translate(-50%, -50%)' };
}
