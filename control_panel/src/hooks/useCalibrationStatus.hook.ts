/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useSyncExternalStore } from 'react';
import {
    CalibrationStatusHandler,
    type CalibrationStatusSnapshot,
} from '../Services/ros/handlers/CalibrationStatus.handler.ts';

export function useCalibrationStatus(): CalibrationStatusSnapshot {
    const handler = CalibrationStatusHandler.getInstance();
    return useSyncExternalStore(handler.subscribe, handler.current);
}
