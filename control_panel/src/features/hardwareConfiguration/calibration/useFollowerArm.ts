/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { useRosConnection } from '../../../hooks/useRosConnection.hook.ts';
import { CalibrationHandler } from '../../../Services/ros/handlers/Calibration.handler.ts';
import { followerMissing } from './calibrationGate.ts';
import type { HardwareIdentity, PluggedArm } from './calibrationModel.ts';

export function useFollowerArm(): PluggedArm | undefined {
    const { isConnected } = useRosConnection();
    const [arm, setArm] = useState<PluggedArm | undefined>();
    useEffect(() => {
        if (!isConnected) return undefined;
        return CalibrationHandler.subscribeStatus((status) => setArm(status.arms.find((plugged) => plugged.open)));
    }, [isConnected]);
    return arm;
}

export function useFollowerMissing(): boolean {
    const { isConnected } = useRosConnection();
    const [missing, setMissing] = useState(false);
    useEffect(() => {
        if (!isConnected) return undefined;
        return CalibrationHandler.subscribeStatus((status) => setMissing(followerMissing(status)));
    }, [isConnected]);
    return missing;
}

export function useCalibrationIdentity(): HardwareIdentity | null {
    const { isConnected } = useRosConnection();
    const [identity, setIdentity] = useState<HardwareIdentity | null>(null);
    useEffect(() => {
        if (!isConnected) return undefined;
        return CalibrationHandler.subscribeStatus((status) => setIdentity(status.identity));
    }, [isConnected]);
    return identity;
}
