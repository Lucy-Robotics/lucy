/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import ROSLIB from 'roslib';
import { useRosConnection } from '../../../hooks/useRosConnection.hook.ts';
import { RosBridgeService } from '../../../Services/ros/ros.service.ts';
import {
    DYNAMIC_JOINT_STATES_TOPIC,
    DYNAMIC_JOINT_STATES_TYPE,
    parseBoardSensors,
    sameSensors,
    type BoardSensors,
    type DynamicJointStateMessage,
} from './sensorsModel.ts';

const THROTTLE_MS = 500;

export function useBoardSensors(): Record<string, BoardSensors> {
    const { isConnected } = useRosConnection();
    const [sensors, setSensors] = useState<Record<string, BoardSensors>>({});

    useEffect(() => {
        const ros = RosBridgeService.getInstance().rosConnection;
        if (!isConnected || !ros) {
            setSensors((previous) => (Object.keys(previous).length === 0 ? previous : {}));
            return;
        }
        const topic = new ROSLIB.Topic({
            ros,
            name: DYNAMIC_JOINT_STATES_TOPIC,
            messageType: DYNAMIC_JOINT_STATES_TYPE,
            throttle_rate: THROTTLE_MS,
        });
        topic.subscribe((message) => {
            const next = parseBoardSensors(message as DynamicJointStateMessage);
            setSensors((previous) => (sameSensors(previous, next) ? previous : next));
        });
        return () => topic.unsubscribe();
    }, [isConnected]);

    return sensors;
}
