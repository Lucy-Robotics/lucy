/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect } from 'react';
import { useThree } from '@react-three/fiber';
import * as THREE from 'three';
import { subscribeTopic } from '../Services/ros/subscribeTopic';

interface Pose {
    position: { x: number; y: number; z: number };
    orientation: { x: number; y: number; z: number; w: number };
}

export function useOdomPose(robot: THREE.Object3D): void {
    const requestFrame = useThree((state) => state.invalidate);

    useEffect(() => subscribeTopic<{ pose: { pose: Pose } }>('/odom', 'nav_msgs/msg/Odometry', (msg) => {
        const { position, orientation } = msg.pose.pose;
        const place = new THREE.Vector3(position.x, position.y, position.z);
        const turn = new THREE.Quaternion(orientation.x, orientation.y, orientation.z, orientation.w);
        if (robot.position.equals(place) && robot.quaternion.equals(turn)) return;
        robot.position.copy(place);
        robot.quaternion.copy(turn);
        requestFrame();
    }), [robot, requestFrame]);
}
