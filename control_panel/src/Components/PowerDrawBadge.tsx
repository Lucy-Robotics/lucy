/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useEffect, useState } from 'react';
import { useJointReadings } from '../hooks/useJointReadings';
import { useRosConnection } from '../hooks/useRosConnection.hook';
import { overCurrent, robotMaxCurrent } from '../Utils/robotPackages';

/** A peak lasts milliseconds: keep the warning up long enough to be read. */
const SHOWN_FOR_MS = 3000;

export const PowerDrawBadge: React.FC<{ robotPackage: string }> = ({ robotPackage }) => {
    const { isConnected } = useRosConnection();
    const { currents } = useJointReadings(isConnected);
    const maxAmps = robotMaxCurrent(robotPackage);
    const total = overCurrent(currents, maxAmps);
    const [shown, setShown] = useState<number | null>(null);

    useEffect(() => {
        if (total !== null) setShown((peak) => Math.max(peak ?? 0, total));
    }, [total]);
    // Counted from the last peak, whatever the readings do meanwhile.
    useEffect(() => {
        if (shown === null) return;
        const timer = setTimeout(() => setShown(null), SHOWN_FOR_MS);
        return () => clearTimeout(timer);
    }, [shown]);

    if (shown === null || maxAmps === null) return null;
    return (
        <div className="chamfer-box power-draw-warning" role="alert">
            Trying to draw {shown.toFixed(1)} A, over the {maxAmps} A supply
        </div>
    );
};
