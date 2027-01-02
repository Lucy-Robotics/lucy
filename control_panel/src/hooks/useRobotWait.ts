/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import type { StackStatus } from '../Utils/stackStatus.ts';

interface RobotWaitInput {
    isAskingLucyd: boolean;
    isConnected: boolean;
    /** The bridge is down and nothing dials it: auto-connect is off. */
    needsConnect: boolean;
    noRobot: boolean;
    isSwitching: boolean;
    /** The robot and backend being switched to: another choice leaves another stack. */
    picked: string;
    switchTimedOut: boolean;
    status: StackStatus | null;
    /** The robot being started, as the menus name it. */
    robotName: string;
    hasConfig: boolean;
    isConfigLoading: boolean;
    configError: string | null;
}

export interface RobotWait {
    /** Why the robot cannot be driven yet, empty once it can. */
    reason: string;
    /** The stack itself is not up: a robot cannot be picked meanwhile. */
    isStarting: boolean;
    /** What the page holds may come from another stack than the one it waits for. */
    isStale: boolean;
    problem: { detail: string; fix: 'dismiss' | 'retry' | 'connect' } | null;
}

const CHECK_TUI = 'Check the Lucy TUI.';

export function useRobotWait(input: RobotWaitInput): RobotWait {
    const { isAskingLucyd, isConnected, needsConnect, noRobot, isSwitching, picked, switchTimedOut, status, robotName, hasConfig, isConfigLoading, configError } = input;

    // The bridge of the robot being left stays up for a moment: only what comes after it drops is new.
    const [leftOldStackFor, setLeftOldStackFor] = useState<string | null>(null);
    useEffect(() => {
        if (isSwitching && !isConnected) setLeftOldStackFor(picked);
        else setLeftOldStackFor((kept) => (isSwitching && kept === picked ? kept : null));
    }, [isSwitching, picked, isConnected]);

    const isStarting = isSwitching || isAskingLucyd || (!isConnected && !noRobot) || status?.status === 'loading' || status?.status === 'stopping';
    if (isStarting) {
        const starting = {
            isStarting,
            isStale: !isConnected || isAskingLucyd || (isSwitching && leftOldStackFor !== picked),
        };
        if (isSwitching && status?.status === 'crashed') {
            return { ...starting, reason: `${robotName} did not start`, problem: { detail: `${status.label}. ${CHECK_TUI}`, fix: 'dismiss' } };
        }
        if (isSwitching && switchTimedOut) {
            return { ...starting, reason: `${robotName} is still not ready`, problem: { detail: `It started 3 minutes ago. ${CHECK_TUI}`, fix: 'dismiss' } };
        }
        if (!isSwitching && status?.status === 'stopping') return { ...starting, reason: `Stopping ${robotName}`, problem: null };
        const isStackStarting = isSwitching || status?.status === 'loading';
        if (needsConnect && !isStackStarting && !isAskingLucyd) {
            return { ...starting, reason: 'Not connected to Lucy', problem: { detail: 'Auto-connect is off in the settings.', fix: 'connect' } };
        }
        return { ...starting, reason: isStackStarting ? `Starting ${robotName}` : 'Connecting to Lucy', problem: null };
    }

    const running = { isStarting, isStale: false };
    if (noRobot) return { ...running, reason: '', problem: null };
    if (configError) return { ...running, reason: 'Robot configuration not loaded', problem: { detail: configError, fix: 'retry' } };
    if (isConfigLoading || !hasConfig) return { ...running, reason: 'Loading the robot configuration', problem: null };
    return { ...running, reason: '', problem: null };
}
