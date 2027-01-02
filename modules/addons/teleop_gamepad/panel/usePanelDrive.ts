/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { robotIsHere, type GamepadStatus } from './gamepadNode.ts';
import { commandFromJoy, fractionsFromJoy, joyFromFractions, releasedJoy, type DriveFractions } from './panelJoy.ts';
import { drivingSource, useChosenSource } from './gamepadSource.ts';
import { useDrivePaused } from './settingsOpen.ts';
import { useBrowserGamepad } from './useBrowserGamepad.ts';
import { useCarJoy } from './useCarJoy.ts';
import { useKeyboardDrive } from './useKeyboardDrive.ts';
import { usePageVisible } from './usePageVisible.ts';
import { usePanelJoyPublisher } from './usePanelJoyPublisher.ts';

const NO_JOY = { axes: [], buttons: [] };
export const TRIED_LINGER_MS = 2000;
export const REST_AFTER_CONTROL_MS = 500;

function useLinger(active: boolean, ms: number) {
    const [on, setOn] = useState(false);
    useEffect(() => {
        if (active) {
            setOn(true);
            return;
        }
        const timer = setTimeout(() => setOn(false), ms);
        return () => clearTimeout(timer);
    }, [active, ms]);
    return active || on;
}

/** The drive pad or the keyboard while held, else this computer's gamepad, published while driving is allowed. */
export function usePanelDrive(status: GamepadStatus | null, allowed: boolean) {
    const pageVisible = usePageVisible();
    const paused = useDrivePaused();
    const live = allowed && pageVisible && !paused && !!status?.controls;
    const [pad, setPad] = useState<DriveFractions | null>(null);
    const [padTried, setPadTried] = useState(false);
    const { drive: keys, held, tried: keysTried } = useKeyboardDrive(live);
    const gamepad = useBrowserGamepad();
    const carJoy = useCarJoy(!useChosenSource());
    const source = drivingSource({ car: carJoy && true, browser: !!gamepad });
    const ownJoy = source === 'browser' ? gamepad?.joy : undefined;

    useEffect(() => {
        if (live) setPadTried(false);
        else setPad(null);
    }, [live]);

    const controls = status?.controls;
    const manual = pad ?? keys;
    // The node drives only once it saw the deadman released: without this the first key press is ignored.
    const justAllowed = useLinger(!live, REST_AFTER_CONTROL_MS);
    const idle = controls && justAllowed ? releasedJoy(controls) : null;
    const joy = !live || !controls ? null : manual ? joyFromFractions(controls, manual) : ownJoy ?? idle;
    usePanelJoyPublisher(joy, controls ? releasedJoy(controls) : NO_JOY);

    const command = joy && controls && status ? commandFromJoy(joy, controls, status, status.boosting) : null;
    const shown = manual ?? (ownJoy && controls ? fractionsFromJoy(ownJoy, controls) : null);
    const driving = !!joy && !!controls && !!joy.buttons[controls.deadman];
    const gamepadTried = !live && !!shown && (shown.throttle !== 0 || shown.steering !== 0);
    const tried = useLinger(!live && (padTried || keysTried || gamepadTried), TRIED_LINGER_MS);
    const setBlockedPad = (value: DriveFractions | null) => setPadTried(value !== null);
    return { pad, setPad: live ? setPad : setBlockedPad, shown, driving, gamepad, unused: source === 'car' && !robotIsHere(), command, held, tried };
}
