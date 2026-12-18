/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import * as THREE from 'three';
import type { URDFRobot } from 'urdf-loader';
import { getMaterialState } from './robotMaterialState';

export const BOARD_MATERIAL = 'board';

export const isBoard = (material: THREE.Material | THREE.Material[]): boolean =>
    !Array.isArray(material) && material.name === BOARD_MATERIAL;

export function isBoardMesh(robot: URDFRobot, object: THREE.Object3D | undefined): object is THREE.Mesh {
    const mesh = object as THREE.Mesh | undefined;
    return Boolean(mesh?.isMesh) && isBoard(getMaterialState(robot).originals.get(mesh!) ?? mesh!.material);
}

const painted = new WeakMap<THREE.Mesh, THREE.MeshPhongMaterial>();

export function paintBoard(robot: URDFRobot, color: string | null): void {
    const { originals } = getMaterialState(robot);
    robot.traverse((obj) => {
        const mesh = obj as THREE.Mesh;
        if (!mesh.isMesh) return;
        const base = originals.get(mesh) ?? mesh.material;
        if (!isBoard(base) || !('color' in base)) return;
        let own = painted.get(mesh);
        if (!own) {
            own = (base as THREE.MeshPhongMaterial).clone();
            own.userData.stockColor ??= own.color.getHex();
            painted.set(mesh, own);
        }
        own.color.set(color ?? own.userData.stockColor);
        if (originals.has(mesh)) originals.set(mesh, own);
        if (mesh.material === base) mesh.material = own;
    });
}
