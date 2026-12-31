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
    /** The last one, maybe not shown yet. */
    jointValue: number;
    hasMoved: boolean;
    isReleased: boolean;
    /** Kept until the slider shows it: the next press starts from there. */
    isSent: boolean;
    timer?: number;
}

interface HeldArrowOptions {
    /** What the slider shows, in the unit of `step`. */
    shown: number;
    step: number;
    getPressStep: () => number;
    toDisplayValue: (jointValue: number) => number;
    toJointValue: (displayValue: number) => number;
    onMove: (jointValue: number) => void;
    onRelease: (jointValue: number) => void;
}

const DIRECTIONS: Record<string, number> = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 };
const OTHER_SLIDER_KEYS = ['Home', 'End', 'PageUp', 'PageDown'];

/** The arrow keys of a slider, in its place: one step for a press, then the time held makes the others, faster and faster. */
export function useHeldArrow({ shown, step, getPressStep, toDisplayValue, toJointValue, onMove, onRelease }: HeldArrowOptions) {
    const heldArrow = useRef<HeldArrow | null>(null);

    const forget = useCallback(() => {
        window.clearTimeout(heldArrow.current?.timer);
        heldArrow.current = null;
    }, []);
    useEffect(() => forget, [forget]);
    useEffect(() => {
        if (heldArrow.current?.isSent) heldArrow.current = null;
    }, [shown]);

    const send = (held: HeldArrow) => {
        if (held.isSent) return;
        held.isSent = held.isReleased;
        if (!held.hasMoved) return;
        onMove(held.jointValue);
        if (held.isReleased) onRelease(held.jointValue);
    };

    // Runs once React has finished. An update inside each key event was not enough: "Maximum update depth exceeded" when they come faster than the page, which goes black.
    const sendSoon = () => {
        const held = heldArrow.current!;
        held.timer ??= window.setTimeout(() => {
            const last = heldArrow.current!;
            last.timer = undefined;
            send(last);
        });
    };

    /** Another way to move the slider begins: what is let go already is sent first. */
    const finish = () => {
        const held = heldArrow.current;
        forget();
        if (held?.isReleased) send(held);
    };

    const handleKeyDown = (e: KeyboardEvent) => {
        // The slider would move, and keep the browser from going back.
        if (e.metaKey || e.ctrlKey || e.altKey) {
            e.stopPropagation();
            return;
        }
        if (OTHER_SLIDER_KEYS.includes(e.key)) finish();
        const direction = DIRECTIONS[e.key];
        if (!direction) return;
        e.stopPropagation();
        e.preventDefault();
        let held = heldArrow.current;
        const wasPressedOutsideSlider = e.repeat && (held?.key !== e.key || held.isReleased);
        if (wasPressedOutsideSlider) return;
        if (!held || !e.repeat) {
            held = {
                key: e.key,
                since: e.timeStamp,
                start: held?.hasMoved ? toDisplayValue(held.jointValue) : shown,
                jointValue: 0,
                hasMoved: Boolean(held?.hasMoved && !held.isSent),
                isReleased: false,
                isSent: false,
                timer: held?.timer,
            };
            heldArrow.current = held;
        }
        const stepsAfterPress = heldSteps(e.timeStamp - held.since) - 1;
        held.jointValue = toJointValue(held.start + direction * (getPressStep() + stepsAfterPress * step));
        held.hasMoved ||= toDisplayValue(held.jointValue) !== held.start;
        sendSoon();
    };

    const handleKeyUp = (e: KeyboardEvent) => {
        if (!DIRECTIONS[e.key]) return;
        e.stopPropagation();
        const held = heldArrow.current;
        if (held?.key !== e.key || held.isReleased) return;
        held.isReleased = true;
        sendSoon();
    };

    return {
        handleKeyDown,
        handleKeyUp,
        forget,
        finish,
        isHeld: () => heldArrow.current?.isReleased === false,
    };
}
