/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useEffect, useRef, useState } from 'react';
import type * as THREE from 'three';
import { STLLoader } from 'three-stdlib';
import { useMeshQuality } from '../hooks/useMeshQuality';
import { useTopic } from '../hooks/useTopic';
import { openMeshSource } from '../Services/meshes/meshSource';
import { parseMeshGlb } from '../Services/meshes/parseMeshGlb';
import { decodeStlPayload, payloadBytes } from '../Utils/mesh.utils';

const CUBE = 1;
const MESH_RESOURCE = 10;
const THROTTLE_MS = 33;
const STALE_MS = 1500;

interface Vec3 { x: number; y: number; z: number }
interface Marker {
    id: number;
    type: number;
    pose: { position: Vec3; orientation: Vec3 & { w: number } };
    scale: Vec3;
    color: { r: number; g: number; b: number; a: number };
    mesh_resource?: string;
}

const cssColor = ({ r, g, b }: Marker['color']) => `rgb(${[r, g, b].map((share) => Math.round(share * 255)).join(', ')})`;

async function loadUnitMesh(path: string, signal: AbortSignal, quality: ReturnType<typeof useMeshQuality>): Promise<THREE.BufferGeometry> {
    const payload = await openMeshSource([path], quality, signal)(path);
    const geometry = payload.encoding.startsWith('glb')
        ? (await parseMeshGlb(payloadBytes(payload).slice().buffer) as THREE.Mesh).geometry
        : new STLLoader().parse(await decodeStlPayload(payload));
    geometry.center().computeBoundingBox();
    const { min, max } = geometry.boundingBox!;
    return geometry.scale(1 / (max.x - min.x), 1 / (max.y - min.y), 1 / (max.z - min.z));
}

function useUnitMesh(path: string | undefined) {
    const quality = useMeshQuality();
    const [geometry, setGeometry] = useState<THREE.BufferGeometry | null>(null);
    useEffect(() => {
        if (!path) return;
        const load = new AbortController();
        let loaded: THREE.BufferGeometry | undefined;
        loadUnitMesh(path, load.signal, quality).then((mesh) => {
            if (load.signal.aborted) return mesh.dispose();
            loaded = mesh;
            setGeometry(mesh);
        }).catch((error: unknown) => {
            if (!load.signal.aborted) console.warn(`${path} is drawn as a box:`, error);
        });
        return () => {
            load.abort();
            loaded?.dispose();
            setGeometry(null);
        };
    }, [path, quality]);
    return geometry;
}

function SceneObject({ marker: { type, pose: { position, orientation }, scale, color, mesh_resource } }: { marker: Marker }) {
    const geometry = useUnitMesh(type === MESH_RESOURCE ? mesh_resource : undefined);
    return (
        <mesh
            position={[position.x, position.y, position.z]}
            quaternion={[orientation.x, orientation.y, orientation.z, orientation.w]}
            scale={[scale.x, scale.y, scale.z]}
        >
            {geometry ? <primitive key="mesh" object={geometry} attach="geometry" /> : <boxGeometry key="box" />}
            <meshStandardMaterial color={cssColor(color)} transparent={color.a < 1} opacity={color.a} />
        </mesh>
    );
}

export const SceneObjects: React.FC = () => {
    const [markers, setMarkers] = useState<Marker[]>([]);
    const staleTimer = useRef<number | undefined>(undefined);

    useTopic<{ markers: Marker[] }>('/lucy/scene_objects', 'visualization_msgs/msg/MarkerArray', true, (message) => {
        window.clearTimeout(staleTimer.current);
        setMarkers(message.markers.filter(({ type }) => type === CUBE || type === MESH_RESOURCE));
        staleTimer.current = window.setTimeout(() => setMarkers([]), STALE_MS);
    }, { throttleMs: THROTTLE_MS });
    useEffect(() => () => window.clearTimeout(staleTimer.current), []);

    return (
        <group rotation={[-Math.PI / 2, 0, 0]}>
            {markers.map((marker) => <SceneObject key={marker.id} marker={marker} />)}
        </group>
    );
};
