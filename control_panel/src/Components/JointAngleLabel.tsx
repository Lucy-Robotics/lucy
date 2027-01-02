/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { Html } from '@react-three/drei';
import * as THREE from 'three';
import type { URDFJoint } from 'urdf-loader';
import { useShowDegrees } from '../hooks/useShowDegrees';
import { shownAngleText, toShownAngle } from '../Utils/jointAngleText';

const LIFT_PX = 36;
const HALF_HEIGHT_PX = 16;

function aboveJoint(anchor: THREE.Object3D, camera: THREE.Camera, size: { width: number; height: number }): [number, number] {
    const { x, y } = new THREE.Vector3().setFromMatrixPosition(anchor.matrixWorld).project(camera);
    return [(1 + x) / 2 * size.width, Math.max((1 - y) / 2 * size.height - LIFT_PX, HALF_HEIGHT_PX)];
}

export const JointAngleLabel: React.FC<{ joint: URDFJoint; angle: number }> = ({ joint, angle }) => {
    const showDegrees = useShowDegrees();

    return (
        <Html
            center
            position={joint.getWorldPosition(new THREE.Vector3()).toArray()}
            calculatePosition={aboveJoint}
            style={{ pointerEvents: 'none', userSelect: 'none' }}
            zIndexRange={[20, 0]}
        >
            <div className="ant-tooltip-container value-bubble">
                {shownAngleText(toShownAngle(angle, showDegrees), showDegrees)}
            </div>
        </Html>
    );
};
