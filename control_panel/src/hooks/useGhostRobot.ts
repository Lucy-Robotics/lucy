/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useMemo } from 'react';
import * as THREE from 'three';
import type { URDFRobot } from 'urdf-loader';
import { isURDFJoint, isURDFLink, isURDFVisual } from '../Utils/robotModel.utils';

function raycastWhenShown(this: THREE.Mesh, raycaster: THREE.Raycaster, hits: THREE.Intersection[]): void {
    let isShown = this.visible;
    this.traverseAncestors(ancestor => { isShown &&= ancestor.visible; });
    if (isShown) THREE.Mesh.prototype.raycast.call(this, raycaster, hits);
}

function isOverlay(obj: THREE.Object3D): boolean {
    return obj.parent !== null && isURDFLink(obj.parent) && !isURDFJoint(obj) && !isURDFVisual(obj);
}

export function useGhostRobot(robot: URDFRobot | null, color: string): URDFRobot | null {
    const { ghost, materials } = useMemo(() => {
        const materials: THREE.MeshStandardMaterial[] = [];
        if (!robot) return { ghost: null, materials };
        const ghost = robot.clone();
        const overlays: THREE.Object3D[] = [];
        ghost.traverse(obj => {
            if (isOverlay(obj)) overlays.push(obj);
        });
        overlays.forEach(obj => obj.removeFromParent());
        ghost.traverse(obj => {
            const mesh = obj as THREE.Mesh;
            if (!mesh.isMesh) return;
            const material = new THREE.MeshStandardMaterial({
                transparent: true,
                depthWrite: false,
                emissiveIntensity: 0.6,
                side: THREE.DoubleSide,
            });
            materials.push(material);
            mesh.material = material;
            mesh.castShadow = false;
            mesh.receiveShadow = false;
            mesh.renderOrder = 10;
            mesh.raycast = raycastWhenShown;
        });
        return { ghost, materials };
    }, [robot]);

    useEffect(() => () => materials.forEach(material => material.dispose()), [materials]);

    useEffect(() => {
        materials.forEach(material => {
            material.color.set(color);
            material.emissive.set(color);
        });
    }, [materials, color]);

    return ghost;
}
