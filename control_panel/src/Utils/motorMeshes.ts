/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type * as THREE from 'three';
import { isURDFLink, isURDFVisual } from './robotModel.utils.ts';

const MOTOR_MESH_FILE = /sts3215/i;

type UrdfChild = THREE.Object3D & { isURDFVisual?: boolean; urdfNode?: Pick<Element, 'querySelector'> | null };

export function isMotorVisual(child: UrdfChild): boolean {
    const file = child.urdfNode?.querySelector('mesh')?.getAttribute('filename') ?? '';
    return Boolean(child.isURDFVisual) && MOTOR_MESH_FILE.test(file);
}

function meshesIn(objects: THREE.Object3D[] = []): Set<THREE.Object3D> {
    const meshes = new Set<THREE.Object3D>();
    objects.forEach((object) => object.traverse((child) => {
        if ((child as THREE.Mesh).isMesh) meshes.add(child);
    }));
    return meshes;
}

export function motorMeshesOf(joint: THREE.Object3D): Set<THREE.Object3D> {
    return meshesIn(joint.parent?.children.filter(isMotorVisual));
}

export function overheatedMeshesOf(joint: THREE.Object3D): Set<THREE.Object3D> {
    const motors = motorMeshesOf(joint);
    return motors.size > 0 ? motors : meshesIn(joint.children.find(isURDFLink)?.children.filter(isURDFVisual));
}
