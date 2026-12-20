/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import type { URDFRobot } from 'urdf-loader';
import type { JointPositions } from '../Utils/jointStateMessage';
import { fadeLinksByDistance } from '../Utils/ghostLinks';
import { smoothJointAngles } from '../Utils/smoothJointAngles';

const FADE_S = 0.3;
// On a demand-rendered canvas the first frame's delta is the whole idle time.
const MAX_FRAME_S = 0.05;

export const RobotGhost: React.FC<{ ghost: URDFRobot; robot: URDFRobot; pose: JointPositions | null; opacity: number }> = ({
    ghost,
    robot,
    pose,
    opacity,
}) => {
    const groupRef = useRef<THREE.Group>(null);
    const fadeRef = useRef(0);
    const displayedRef = useRef<Map<string, number>>(new Map());

    useFrame(({ invalidate }, delta) => {
        const group = groupRef.current;
        if (!group || (!pose && fadeRef.current === 0)) return;
        const step = Math.min(delta, MAX_FRAME_S) / FADE_S;
        fadeRef.current = THREE.MathUtils.clamp(fadeRef.current + (pose ? step : -step), 0, 1);
        group.visible = fadeRef.current > 0;
        if (!group.visible) displayedRef.current.clear();
        if (fadeRef.current !== (pose ? 1 : 0)) invalidate();

        if (pose) {
            for (const [name, joint] of Object.entries(ghost.joints)) {
                const real = robot.joints[name];
                if (real) joint.setJointValue(...real.jointValue);
            }
            // Applied last so a target also moves the joints mimicking it.
            const displayed = displayedRef.current;
            if (Object.keys(smoothJointAngles(displayed, Object.entries(pose), ghost, delta)).length > 0) invalidate();
            for (const name of Object.keys(pose)) {
                ghost.joints[name]?.setJointValue(displayed.get(name)!);
            }
        }
        fadeLinksByDistance(ghost, robot, opacity * fadeRef.current);
    });

    return (
        <group ref={groupRef} rotation={[-Math.PI / 2, 0, 0]} visible={false}>
            <primitive object={ghost} />
        </group>
    );
};
