/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import * as THREE from 'three';
import type { URDFRobot } from 'urdf-loader';
import type { PartNameOf } from '../Utils/robotParts';
import { attachHoverGlow, type HoverGlow } from '../Utils/hoverGlow';

const GLOW_OPACITY = 0.15;

export function useHoverGlow(
    robot: URDFRobot,
    hoveredPartName: string | null,
    partNameOf: PartNameOf,
    color: string,
): void {
    const scene = useThree((state) => state.scene);
    const glowRef = useRef<HoverGlow | null>(null);

    useEffect(() => {
        if (!hoveredPartName) return;
        const material = new THREE.MeshBasicMaterial({
            color,
            transparent: true,
            opacity: GLOW_OPACITY,
            blending: THREE.AdditiveBlending,
            depthWrite: false,
            toneMapped: false,
        });
        const glow = attachHoverGlow(scene, robot, hoveredPartName, partNameOf, material);
        glowRef.current = glow;
        return () => {
            glow.detach();
            glowRef.current = null;
            material.dispose();
        };
    }, [scene, robot, hoveredPartName, partNameOf, color]);

    useFrame(() => glowRef.current?.follow());
}
