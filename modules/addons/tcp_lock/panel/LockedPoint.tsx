/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { Vector3 } from 'three';
import { useThemeColors3D } from '@panel/hooks/useThemeColors3D.ts';

const RADIUS_M = 0.006;

/** The point held, seen through the gripper that surrounds it. */
export const LockedPoint = ({ point }: { point: Vector3 }) => {
    const { accent } = useThemeColors3D();
    return (
        <mesh position={point} renderOrder={1}>
            <sphereGeometry args={[RADIUS_M, 24, 16]} />
            <meshBasicMaterial color={accent} depthTest={false} transparent />
        </mesh>
    );
};
