/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import type { GamepadStatus } from './gamepadNode.ts';
import { commandFromJoy, fractionsFromJoy, joyFromFractions, releasedJoy, type DriveFractions } from './panelJoy.ts';
import { useBrowserGamepad } from './useBrowserGamepad.ts';
import { useKeyboardDrive } from './useKeyboardDrive.ts';
import { usePageVisible } from './usePageVisible.ts';
import { usePanelJoyPublisher } from './usePanelJoyPublisher.ts';

const NO_JOY = { axes: [], buttons: [] };

/** The drive pad or the keyboard while held, else this computer's gamepad, published while driving is allowed. */
export function usePanelDrive(status: GamepadStatus | null, allowed: boolean, keyboardOn: boolean) {
    const pageVisible = usePageVisible();
    const live = allowed && pageVisible && !!status?.controls;
    const [pad, setPad] = useState<DriveFractions | null>(null);
    const keys = useKeyboardDrive(live && keyboardOn);
    const gamepad = useBrowserGamepad(status?.controller ?? 'xbox');

    useEffect(() => {
        if (!live) setPad(null);
    }, [live]);

    const controls = status?.controls;
    const manual = pad ?? keys;
    const joy = !live || !controls ? null : manual ? joyFromFractions(controls, manual) : gamepad?.joy ?? null;
    usePanelJoyPublisher(joy, controls ? releasedJoy(controls) : NO_JOY);

    const command = joy && controls && status ? commandFromJoy(joy, controls, status, status.boosting) : null;
    const shown = manual ?? (gamepad && controls ? fractionsFromJoy(gamepad.joy, controls) : null);
    const driving = !!joy && !!controls && !!joy.buttons[controls.deadman];
    return { pad, setPad: live ? setPad : () => {}, shown, driving, gamepad, command };
}
