/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import * as THREE from 'three';
import type { URDFRobot } from 'urdf-loader';
import { TARGET_REACHED_TOLERANCE_RAD, isURDFVisual } from './robotModel.utils';
import { linkDivergence } from './linkDivergence';

// Wide because a far link is still about 3 tolerances off when its joints count as arrived.
export const FULL_OPACITY_DIVERGENCE = 10;
const DRAG_FADE_DIVERGENCE = [0.25, 1] as const;

const ghostRoot = new THREE.Matrix4();
const robotRoot = new THREE.Matrix4();
const ghostLink = new THREE.Matrix4();
const robotLink = new THREE.Matrix4();

export function fadeLinksByDistance(ghost: URDFRobot, robot: URDFRobot, opacity: number, isDragged = false): void {
    const [hidden, full] = isDragged ? DRAG_FADE_DIVERGENCE : [1, FULL_OPACITY_DIVERGENCE];
    ghost.updateMatrixWorld(true);
    ghostRoot.copy(ghost.matrixWorld).invert();
    robotRoot.copy(robot.matrixWorld).invert();
    for (const [name, link] of Object.entries(ghost.links)) {
        const real = robot.links[name];
        const divergence = !real ? Infinity : linkDivergence(
            ghostLink.multiplyMatrices(ghostRoot, link.matrixWorld),
            robotLink.multiplyMatrices(robotRoot, real.matrixWorld),
            TARGET_REACHED_TOLERANCE_RAD,
        );
        const linkOpacity = opacity * THREE.MathUtils.smoothstep(divergence, hidden, full);
        for (const child of link.children) {
            if (!isURDFVisual(child)) continue;
            child.visible = linkOpacity > 0;
            child.traverse(obj => {
                const mesh = obj as THREE.Mesh;
                if (mesh.isMesh) (mesh.material as THREE.Material).opacity = linkOpacity;
            });
        }
    }
}
