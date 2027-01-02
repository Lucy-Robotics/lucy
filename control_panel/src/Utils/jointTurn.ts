/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import * as THREE from 'three';
import type { URDFJoint } from 'urdf-loader';

const SIDE_VIEW_COS = 0.3;
const MIN_LEVER_M = 0.02;

export interface JointTurn {
    plane: THREE.Plane;
    angleBetween: (from: THREE.Vector3, to: THREE.Vector3) => number;
}

export function jointTurnOf(joint: URDFJoint, grabbed: THREE.Vector3, view: THREE.Vector3): JointTurn {
    const axis = joint.axis.clone().transformDirection(joint.matrixWorld);
    const center = new THREE.Vector3().setFromMatrixPosition(joint.matrixWorld);
    center.addScaledVector(axis, grabbed.clone().sub(center).dot(axis));
    const planeFacing = (normal: THREE.Vector3) => new THREE.Plane().setFromNormalAndCoplanarPoint(normal, grabbed);

    if (Math.abs(axis.dot(view)) < SIDE_VIEW_COS) {
        const lever = grabbed.clone().sub(center);
        const nearSideMotion = new THREE.Vector3().crossVectors(view, axis).normalize();
        const motion = lever.dot(view) > 0 ? nearSideMotion.negate() : nearSideMotion;
        const radius = Math.max(lever.length(), MIN_LEVER_M);
        return {
            plane: planeFacing(view),
            angleBetween: (from, to) => to.clone().sub(from).dot(motion) / radius,
        };
    }

    return {
        plane: planeFacing(axis),
        angleBetween: (from, to) => {
            const start = from.clone().sub(center);
            const end = to.clone().sub(center);
            const angle = Math.atan2(new THREE.Vector3().crossVectors(start, end).dot(axis), start.dot(end));
            return angle * Math.min(1, end.length() / MIN_LEVER_M);
        },
    };
}
