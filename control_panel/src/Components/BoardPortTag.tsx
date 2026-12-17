/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useMemo } from 'react';
import { Html } from '@react-three/drei';
import { message } from 'antd';
import * as THREE from 'three';

export function copyPort(port: string): void {
    navigator.clipboard.writeText(port).then(
        () => message.success({ content: `Copied ${port}`, key: 'board-port' }),
        () => message.error({ content: 'Could not copy the USB port', key: 'board-port' }),
    );
}

export const BoardPortTag: React.FC<{ board: THREE.Mesh; space: THREE.Object3D; port: string }> = ({ board, space, port }) => {
    const position = useMemo(
        () => space.worldToLocal(new THREE.Box3().setFromObject(board).getCenter(new THREE.Vector3())),
        [board, space],
    );
    return (
        <Html position={position} center style={{ pointerEvents: 'none' }}>
            <div className="board-port-tag">
                {port}
                <span>click to copy</span>
            </div>
        </Html>
    );
};
