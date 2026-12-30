/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useRef, type KeyboardEvent } from 'react';
import { heldSteps } from '../Utils/heldSteps.ts';

interface HeldArrow {
    key: string;
    since: number;
    start: number;
    direction: number;
    /** The last one, maybe not shown yet. */
    jointValue?: number;
    timer?: number;
}

interface HeldArrowOptions {
    /** What the slider shows, in the unit of `step`. */
    shown: number;
    step: number;
    toDisplayValue: (jointValue: number) => number;
    toJointValue: (displayValue: number) => number;
    onMove: (jointValue: number) => void;
}

/** An arrow key held on a slider: the slider makes the first step, then the time held makes the others, faster and faster. */
export function useHeldArrow({ shown, step, toDisplayValue, toJointValue, onMove }: HeldArrowOptions) {
    const heldArrow = useRef<HeldArrow | null>(null);

    const forget = useCallback(() => {
        window.clearTimeout(heldArrow.current?.timer);
        heldArrow.current = null;
    }, []);
    useEffect(() => forget, [forget]);

    const handleKeyDown = (e: KeyboardEvent) => {
        // The slider would move, and keep the browser from going back.
        if (e.metaKey || e.ctrlKey || e.altKey) {
            e.stopPropagation();
            return;
        }
        const held = heldArrow.current;
        if (held?.key !== e.key || !e.repeat) {
            const start = held?.jointValue === undefined ? shown : toDisplayValue(held.jointValue);
            forget();
            if (e.key.startsWith('Arrow')) heldArrow.current = { key: e.key, since: e.timeStamp, start, direction: 0 };
            return;
        }
        e.stopPropagation();
        e.preventDefault();
        if (held.direction === 0) return;
        held.jointValue = toJointValue(held.start + held.direction * heldSteps(e.timeStamp - held.since) * step);
        // Runs once React has finished. One update for each painted frame was not enough: "Maximum update depth exceeded" on a slow page, which goes black.
        held.timer ??= window.setTimeout(() => {
            held.timer = undefined;
            onMove(held.jointValue!);
        });
    };

    /** The joint value for a step made by the slider, when an arrow key makes it. */
    const firstStep = (sliderValue: number): number | undefined => {
        const held = heldArrow.current;
        if (!held) return undefined;
        held.direction = Math.sign(sliderValue - shown);
        held.jointValue = toJointValue(held.start + held.direction * step);
        return held.jointValue;
    };

    return {
        handleKeyDown,
        firstStep,
        forget,
        isHeld: () => heldArrow.current !== null,
        lastValue: () => heldArrow.current?.jointValue,
    };
}
