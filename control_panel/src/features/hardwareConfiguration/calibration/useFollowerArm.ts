/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { useRosConnection } from '../../../hooks/useRosConnection.hook.ts';
import { CalibrationHandler } from '../../../Services/ros/handlers/Calibration.handler.ts';
import type { PluggedArm } from './calibrationModel.ts';

export function useFollowerArm(): PluggedArm | undefined {
    const { isConnected } = useRosConnection();
    const [arm, setArm] = useState<PluggedArm | undefined>();
    useEffect(() => {
        if (!isConnected) return undefined;
        return CalibrationHandler.subscribeStatus((status) => setArm(status.arms.find((plugged) => plugged.open)));
    }, [isConnected]);
    return arm;
}
