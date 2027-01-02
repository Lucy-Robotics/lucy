/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useContext, useEffect, useRef } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import * as THREE from 'three';
import type { URDFRobot } from 'urdf-loader';
import type { JointPositions } from '../Utils/jointStateMessage';
import { fadeLinksByDistance } from '../Utils/ghostLinks';
import { JointMoveContext, useJointMove } from '../hooks/useJointMove';

const FADE_S = 0.3;
const MIN_DRAG_OPACITY = 0.4;
// On a demand-rendered canvas the first frame's delta is the whole idle time.
const MAX_FRAME_S = 0.05;

export interface RobotGhostProps {
    ghost: URDFRobot;
    robot: URDFRobot;
    pose: JointPositions | null;
    opacity: number;
    isDragged?: boolean;
}

export const RobotGhost: React.FC<RobotGhostProps> = ({ ghost, robot, pose: sharedPose, opacity, isDragged = false }) => {
    const requestFrame = useThree((state) => state.invalidate);
    const move = useJointMove(useContext(JointMoveContext));
    const pose = move ? { ...sharedPose, [move.name]: move.value } : sharedPose;
    const groupRef = useRef<THREE.Group>(null);
    const fadeRef = useRef(0);

    useEffect(() => requestFrame(), [requestFrame, move, isDragged]);

    useFrame(({ invalidate }, delta) => {
        const group = groupRef.current;
        if (!group || (!pose && fadeRef.current === 0)) return;
        const step = Math.min(delta, MAX_FRAME_S) / FADE_S;
        fadeRef.current = THREE.MathUtils.clamp(fadeRef.current + (pose ? step : -step), 0, 1);
        group.visible = fadeRef.current > 0;
        if (fadeRef.current !== (pose ? 1 : 0)) invalidate();

        if (pose) {
            ghost.position.copy(robot.position);
            ghost.quaternion.copy(robot.quaternion);
            for (const [name, joint] of Object.entries(ghost.joints)) {
                const real = robot.joints[name];
                if (real) joint.setJointValue(...real.jointValue);
            }
            // Applied last so a target also moves the joints mimicking it.
            for (const [name, value] of Object.entries(pose)) {
                ghost.joints[name]?.setJointValue(value);
            }
        }
        const shownOpacity = isDragged ? Math.max(opacity, MIN_DRAG_OPACITY) : opacity;
        fadeLinksByDistance(ghost, robot, shownOpacity * fadeRef.current, isDragged);
    });

    return (
        <group ref={groupRef} rotation={[-Math.PI / 2, 0, 0]} visible={false}>
            <primitive object={ghost} />
        </group>
    );
};
