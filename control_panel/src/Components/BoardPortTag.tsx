/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useMemo } from 'react';
import { Html } from '@react-three/drei';
import * as THREE from 'three';
import { CopyLabel } from './CopyButton';
import type { CopyState } from '../hooks/useCopy';

export const BoardPortTag: React.FC<{ board: THREE.Mesh; space: THREE.Object3D; port: string; copyState: CopyState }> = ({ board, space, port, copyState }) => {
    const position = useMemo(
        () => space.worldToLocal(new THREE.Box3().setFromObject(board).getCenter(new THREE.Vector3())).toArray(),
        [board, space],
    );
    return (
        <Html position={position} center style={{ pointerEvents: 'none' }}>
            <div className="chamfer-box board-port-tag">
                {port}
                <CopyLabel state={copyState} />
            </div>
        </Html>
    );
};
