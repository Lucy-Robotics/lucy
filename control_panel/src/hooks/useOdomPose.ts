/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import type * as THREE from 'three';
import { subscribeTopic } from '../Services/ros/subscribeTopic';

interface Pose {
    position: { x: number; y: number; z: number };
    orientation: { x: number; y: number; z: number; w: number };
}

export function useOdomPose(robot: THREE.Object3D): void {
    const latest = useRef<Pose | null>(null);

    useEffect(() => subscribeTopic<{ pose: { pose: Pose } }>('/odom', 'nav_msgs/msg/Odometry', (msg) => {
        latest.current = msg.pose.pose;
    }), []);

    useFrame(({ invalidate }) => {
        const pose = latest.current;
        if (!pose) return;
        latest.current = null;
        robot.position.set(pose.position.x, pose.position.y, pose.position.z);
        robot.quaternion.set(pose.orientation.x, pose.orientation.y, pose.orientation.z, pose.orientation.w);
        invalidate();
    });
}
