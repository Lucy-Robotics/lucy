/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { useRosConnection } from '../../../hooks/useRosConnection.hook.ts';
import { CalibrationHandler } from '../../../Services/ros/handlers/Calibration.handler.ts';

export function useFollowerSerial(): string {
    const { isConnected } = useRosConnection();
    const [serial, setSerial] = useState('');
    useEffect(() => {
        if (!isConnected) return undefined;
        return CalibrationHandler.subscribeStatus((status) => setSerial(status.arms.find((arm) => arm.open)?.serial ?? ''));
    }, [isConnected]);
    return serial;
}
