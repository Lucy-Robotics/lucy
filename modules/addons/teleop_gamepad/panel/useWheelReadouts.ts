/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import { useTopic } from '@panel/hooks/useTopic.ts';
import { stringParam } from './wheelDriveReadout.ts';

const READOUT_THROTTLE_MS = 100;

/** Speed from the odometry, battery and steering joint as the robot publishes them. */
export function useWheelReadouts(params: Record<string, unknown>) {
    const [speed, setSpeed] = useState<number | null>(null);
    const [battery, setBattery] = useState<{ voltage: number; percentage: number } | null>(null);
    const [angle, setAngle] = useState<number | null>(null);
    const steeringJoint = stringParam(params, 'steering_joint', 'front_left_steering');

    useTopic<{ twist: { twist: { linear: { x: number } } } }>(
        stringParam(params, 'odometry_topic', '/odom'), 'nav_msgs/msg/Odometry', true,
        (msg) => setSpeed(msg.twist.twist.linear.x), { throttleMs: READOUT_THROTTLE_MS },
    );
    useTopic<{ voltage: number; percentage: number }>(
        stringParam(params, 'battery_topic', '/battery'), 'sensor_msgs/msg/BatteryState', true, setBattery,
    );
    useTopic<{ name: string[]; position: number[] }>(
        '/joint_states', 'sensor_msgs/msg/JointState', true,
        ({ name, position }) => setAngle(position[name.indexOf(steeringJoint)] ?? null),
        { throttleMs: READOUT_THROTTLE_MS },
    );
    return { speed, battery, angle };
}
