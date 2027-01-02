/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { useRosConnection } from '../../../hooks/useRosConnection.hook.ts';
import { CalibrationHandler } from '../../../Services/ros/handlers/Calibration.handler.ts';
import { followerMissing } from './calibrationGate.ts';
import type { CalibrationStatus, HardwareIdentity, PluggedArm } from './calibrationModel.ts';

/** What the calibration of the connected robot reports. Forgotten with the connection: the next robot may be simulated and report nothing. */
export function useCalibrationStatus(): CalibrationStatus | null {
    const { isConnected } = useRosConnection();
    const [status, setStatus] = useState<CalibrationStatus | null>(null);
    useEffect(() => {
        if (!isConnected) return undefined;
        const unsubscribe = CalibrationHandler.subscribeStatus(setStatus);
        return () => {
            unsubscribe();
            setStatus(null);
        };
    }, [isConnected]);
    return status;
}

export function useFollowerArm(): { arm?: PluggedArm; missing: boolean } {
    const status = useCalibrationStatus();
    return { arm: status?.arms.find((plugged) => plugged.open), missing: status !== null && followerMissing(status) };
}

export function useCalibrationIdentity(): HardwareIdentity | null {
    return useCalibrationStatus()?.identity ?? null;
}
