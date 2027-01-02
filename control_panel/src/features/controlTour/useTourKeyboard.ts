/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, type RefObject } from 'react';
import type { TourStep } from './tourSteps.ts';
import { tourTargets } from './tourTargets.ts';

const FOCUSABLE = 'a[href], button:not(:disabled), input:not(:disabled), [tabindex="0"]';
const OPEN_MENU = '.ant-dropdown:not(.ant-dropdown-hidden)';

const focusables = (area: HTMLElement) => [area, ...area.querySelectorAll<HTMLElement>(FOCUSABLE)]
    .filter((element) => element.matches(FOCUSABLE));

export function useTourKeyboard(dialogRef: RefObject<HTMLElement | null>, step: TourStep, onSkip: () => void) {
    useEffect(() => {
        const dialog = dialogRef.current!;
        const isUsable = [dialog, ...tourTargets(step)].some((area) => area.contains(document.activeElement));
        if (!isUsable) dialog.focus();
    }, [dialogRef, step]);

    useEffect(() => {
        const handleKey = (event: KeyboardEvent) => {
            if (document.querySelector(OPEN_MENU)) return;
            if (event.key === 'Escape') {
                onSkip();
                return;
            }
            if (event.key !== 'Tab') return;
            event.preventDefault();
            const stops = [...tourTargets(step), dialogRef.current!].flatMap(focusables);
            const current = stops.indexOf(document.activeElement as HTMLElement);
            const next = event.shiftKey ? (current <= 0 ? stops.length : current) - 1 : (current + 1) % stops.length;
            stops[next]?.focus();
        };
        window.addEventListener('keydown', handleKey, true);
        return () => window.removeEventListener('keydown', handleKey, true);
    }, [dialogRef, step, onSkip]);
}
