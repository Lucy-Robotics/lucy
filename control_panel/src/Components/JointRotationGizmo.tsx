/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useContext, useEffect, useMemo, useRef, useState } from 'react';
import { useFrame, useThree, type ThreeEvent } from '@react-three/fiber';
import * as THREE from 'three';
import type { URDFJoint } from 'urdf-loader';
import { useJointDrag, type JointDragOptions } from '../hooks/useJointDrag';
import { JointMoveContext, useJointMove } from '../hooks/useJointMove';
import type { ThemeColors3D } from '../hooks/useThemeColors3D';
import { getJointAngle, urdfNameOf } from '../Utils/robotModel.utils';
import { jointRingRadius, jointZeroBasis, placeAtJoint } from '../Utils/jointFrame.utils';
import { JointAngleLabel } from './JointAngleLabel';

const RENDER_ORDER = 1000;
const FADE_IN_S = 0.12;

function overlayMaterial(opacity: number) {
    return new THREE.MeshBasicMaterial({
        opacity,
        transparent: true,
        depthTest: false,
        depthWrite: false,
        toneMapped: false,
        side: THREE.DoubleSide,
    });
}

const onRingPlane = (ring: THREE.Object3D, point: THREE.Vector3) => ring.localToWorld(ring.worldToLocal(point.clone()).setZ(0));

function angleOnRing(ring: THREE.Object3D, point: THREE.Vector3): number {
    const { x, y } = ring.worldToLocal(point.clone());
    return Math.atan2(y, x);
}

export interface JointRotationGizmoProps extends JointDragOptions {
    joint: URDFJoint | null;
    colors: ThemeColors3D;
}

export const JointRotationGizmo: React.FC<JointRotationGizmoProps> = ({ joint, colors, ...options }) => {
    const { isControlOn, joints } = options;
    const canvas = useThree(state => state.gl.domElement);
    const move = useJointMove(useContext(JointMoveContext));
    const { dragged, startDrag } = useJointDrag(joint, options);
    const isDragging = dragged !== null;
    const [isHovered, setIsHovered] = useState(false);
    const groupRef = useRef<THREE.Group>(null);
    const knobRef = useRef<THREE.Mesh>(null);
    const knobAngleRef = useRef(0);
    const pressRef = useRef({ knobAngle: 0, jointAngle: 0 });
    const fadeRef = useRef(0);

    const radius = useMemo(() => (joint ? jointRingRadius(joint) : 0.16), [joint]);
    const zeroBasis = useMemo(() => (joint ? jointZeroBasis(joint) : new THREE.Quaternion()), [joint]);

    const mats = useMemo(() => ({
        ring: overlayMaterial(0.55),
        knob: overlayMaterial(1),
    }), []);

    useEffect(() => () => Object.values(mats).forEach(m => m.dispose()), [mats]);

    const geos = useMemo(() => ({
        ring: new THREE.TorusGeometry(radius, radius * 0.008, 6, 128),
        hitbox: new THREE.TorusGeometry(radius, radius * 0.38, 16, 48),
        knob: new THREE.CircleGeometry(radius * 0.035, 24),
    }), [radius]);

    useEffect(() => () => Object.values(geos).forEach(g => g.dispose()), [geos]);

    useEffect(() => {
        fadeRef.current = 0;
        return () => setIsHovered(false);
    }, [joint, isControlOn]);

    const handlePointerDown = (press: ThreeEvent<PointerEvent>) => {
        const group = groupRef.current;
        if (!joint || !group) return;
        pressRef.current = { knobAngle: angleOnRing(group, press.point), jointAngle: getJointAngle(joint) };
        startDrag(press, joint, onRingPlane(group, press.point));
    };

    const handlePointerMove = (e: ThreeEvent<PointerEvent>) => {
        const group = groupRef.current;
        if (e.buttons || !group) return;
        knobAngleRef.current = angleOnRing(group, e.point);
        canvas.style.cursor = 'grab';
        setIsHovered(true);
    };

    const handlePointerOut = (e: ThreeEvent<PointerEvent>) => {
        setIsHovered(false);
        if (!e.buttons) canvas.style.cursor = 'auto';
    };

    useFrame(({ invalidate }, delta) => {
        const group = groupRef.current;
        if (!joint || !group) return;
        if (!isDragging) placeAtJoint(group, joint, zeroBasis);

        fadeRef.current = Math.min(1, fadeRef.current + delta / FADE_IN_S);
        if (fadeRef.current < 1) invalidate();
        const fade = fadeRef.current;
        mats.ring.color.set(isDragging ? colors.ghost : colors.accent);
        mats.knob.color.set(isDragging ? colors.ghost : colors.active);
        mats.ring.opacity = (isDragging ? 1 : isHovered ? 0.9 : 0.55) * fade;
        mats.knob.opacity = fade;

        if (isDragging && move) knobAngleRef.current = pressRef.current.knobAngle + move.value - pressRef.current.jointAngle;
        knobRef.current?.position.set(Math.cos(knobAngleRef.current) * radius, Math.sin(knobAngleRef.current) * radius, 0);
    });

    if (!isControlOn || !joint) return null;

    const jointName = urdfNameOf(joint);
    const commanded = move?.name === jointName ? move.value : joints?.find(({ name }) => name === jointName)?.currentValue;

    return (
        <>
            <group ref={groupRef}>
                <mesh geometry={geos.ring} material={mats.ring} renderOrder={RENDER_ORDER} />
                <mesh ref={knobRef} geometry={geos.knob} material={mats.knob} renderOrder={RENDER_ORDER + 1} visible={isHovered || isDragging} />
                <mesh
                    geometry={geos.hitbox}
                    userData={{ isGizmoHit: true }}
                    onPointerDown={handlePointerDown}
                    onPointerMove={handlePointerMove}
                    onPointerOut={handlePointerOut}
                >
                    <meshBasicMaterial transparent opacity={0} depthTest={false} depthWrite={false} colorWrite={false} />
                </mesh>
            </group>
            {(isHovered || isDragging) && <JointAngleLabel joint={joint} angle={commanded ?? getJointAngle(joint)} />}
        </>
    );
};
