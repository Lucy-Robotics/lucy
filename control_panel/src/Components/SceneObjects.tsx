/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useEffect, useRef, useState } from 'react';
import { useTopic } from '../hooks/useTopic';

const CUBE = 1;
const THROTTLE_MS = 33;
const STALE_MS = 1500;

interface Vec3 { x: number; y: number; z: number }
interface Marker {
    id: number;
    type: number;
    pose: { position: Vec3; orientation: Vec3 & { w: number } };
    scale: Vec3;
    color: { r: number; g: number; b: number; a: number };
}

const cssColor = ({ r, g, b }: Marker['color']) => `rgb(${[r, g, b].map((share) => Math.round(share * 255)).join(', ')})`;

export const SceneObjects: React.FC = () => {
    const [markers, setMarkers] = useState<Marker[]>([]);
    const staleTimer = useRef<number | undefined>(undefined);

    useTopic<{ markers: Marker[] }>('/lucy/scene_objects', 'visualization_msgs/msg/MarkerArray', true, (message) => {
        window.clearTimeout(staleTimer.current);
        setMarkers(message.markers.filter(({ type }) => type === CUBE));
        staleTimer.current = window.setTimeout(() => setMarkers([]), STALE_MS);
    }, { throttleMs: THROTTLE_MS });
    useEffect(() => () => window.clearTimeout(staleTimer.current), []);

    return (
        <group rotation={[-Math.PI / 2, 0, 0]}>
            {markers.map(({ id, pose: { position, orientation }, scale, color }) => (
                <mesh
                    key={id}
                    position={[position.x, position.y, position.z]}
                    quaternion={[orientation.x, orientation.y, orientation.z, orientation.w]}
                    scale={[scale.x, scale.y, scale.z]}
                >
                    <boxGeometry />
                    <meshStandardMaterial color={cssColor(color)} transparent={color.a < 1} opacity={color.a} />
                </mesh>
            ))}
        </group>
    );
};
