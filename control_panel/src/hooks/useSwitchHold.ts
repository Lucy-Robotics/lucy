/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef, useState } from 'react';

/** Longest wait for the robot once its switch is over: past it, the page shows what it has. */
const SETTLE_TIMEOUT_MS = 10_000;

interface SwitchHoldInput {
    isSwitching: boolean;
    hasProblem: boolean;
    /** What the page needs to draw the new robot is there. */
    isSettled: boolean;
}

/** True from the click on a robot or backend until the new one can be drawn: the page does not change meanwhile. */
export function useSwitchHold({ isSwitching, hasProblem, isSettled }: SwitchHoldInput): boolean {
    const [wasHeld, setWasHeld] = useState(false);
    // Holding again once a problem clears would freeze the page on that problem.
    const [hadProblem, setHadProblem] = useState(false);
    const isReleased = hasProblem || (hadProblem && isSwitching);
    if (isReleased !== hadProblem) setHadProblem(isReleased);
    const isHeld = !isReleased && (isSwitching || (wasHeld && !isSettled));
    if (isHeld !== wasHeld) setWasHeld(isHeld);

    useEffect(() => {
        if (!isHeld || isSwitching) return;
        const timer = setTimeout(() => setWasHeld(false), SETTLE_TIMEOUT_MS);
        return () => clearTimeout(timer);
    }, [isHeld, isSwitching]);

    return isHeld;
}

/** The value of the last render before the hold, then the live one again. */
export function useHeld<T>(value: T, isHeld: boolean): T {
    const shown = useRef(value);
    if (!isHeld) shown.current = value;
    return shown.current;
}
