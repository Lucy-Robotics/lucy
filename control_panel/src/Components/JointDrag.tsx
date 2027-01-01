/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useContext, useEffect, useMemo, useRef, useState } from 'react';
import { useThree, type ThreeEvent } from '@react-three/fiber';
import { Html } from '@react-three/drei';
import type { OrbitControls } from 'three-stdlib';
import * as THREE from 'three';
import type { URDFJoint, URDFRobot } from 'urdf-loader';
import type { JointControlState } from '../Constants/robotTypes';
import { JointMoveContext, useJointMove } from '../hooks/useJointMove';
import { clampRad } from '../Utils/actuatorJointMapping';
import { jointTurnOf } from '../Utils/jointTurn';
import { robotPartNames } from '../Utils/robotParts';
import {
    CLICK_DRAG_THRESHOLD_PX,
    findJointForLink,
    getJointAngle,
    urdfNameOf,
    type ActuatedJointNames,
} from '../Utils/robotModel.utils';

const LABEL_LIFT_PX = 36;

export interface JointDragProps {
    robot: URDFRobot;
    ghost: URDFRobot | null;
    isControlOn: boolean;
    joints?: JointControlState[];
    actuatedJointNames?: ActuatedJointNames;
    onJointValueChange?: (name: string, value: number) => void;
    color: string;
    children: React.ReactNode;
}

export const JointDrag: React.FC<JointDragProps> = ({
    robot,
    ghost,
    isControlOn,
    joints,
    actuatedJointNames,
    onJointValueChange,
    color,
    children,
}) => {
    const get = useThree(state => state.get);
    const jointMove = useContext(JointMoveContext);
    const move = useJointMove(jointMove);
    const partNameOf = useMemo(() => robotPartNames(robot, actuatedJointNames), [robot, actuatedJointNames]);
    const [dragged, setDragged] = useState<URDFJoint | null>(null);
    const cancelRef = useRef<(() => void) | null>(null);
    const isDraggedLost = dragged !== null && !joints?.some(({ name }) => name === urdfNameOf(dragged));

    useEffect(() => () => cancelRef.current?.(), [robot, isControlOn, isDraggedLost]);

    const grabbedJoint = (object: THREE.Object3D): URDFJoint | null => {
        const model = ghost?.getObjectById(object.id) ? ghost : robot;
        const partName = partNameOf(object);
        const joint = partName ? findJointForLink(model.links[partName], model, actuatedJointNames) : null;
        return joint?.jointType === 'revolute' || joint?.jointType === 'continuous' ? joint : null;
    };

    const handlePointerDown = (press: ThreeEvent<PointerEvent>) => {
        const isCameraGesture = !press.isPrimary || press.button !== 0 || press.shiftKey || press.ctrlKey || press.metaKey;
        if (!isControlOn || isCameraGesture || press.object !== press.intersections[0].object) return;
        const joint = grabbedJoint(press.object);
        const range = joint && joints?.find(({ name }) => name === urdfNameOf(joint));
        if (!joint || !range) return;

        const canvas = get().gl.domElement;
        const controls = get().controls as OrbitControls | null;
        const turn = jointTurnOf(joint, press.point, press.ray.direction);
        const raycaster = new THREE.Raycaster();
        const listeners = new AbortController();
        let angle = getJointAngle(joint);
        let lastPoint = press.point.clone();
        let target: number | null = null;

        const stop = () => {
            listeners.abort();
            cancelRef.current = null;
            if (controls) controls.enableRotate = true;
            canvas.style.cursor = 'auto';
            setDragged(null);
            if (target !== null) jointMove?.release();
        };
        const finish = () => {
            if (target !== null) onJointValueChange?.(range.name, target);
            stop();
        };
        const pointUnder = ({ clientX, clientY }: PointerEvent) => {
            const { left, top, width, height } = canvas.getBoundingClientRect();
            const pointer = new THREE.Vector2(((clientX - left) / width) * 2 - 1, 1 - ((clientY - top) / height) * 2);
            raycaster.setFromCamera(pointer, get().camera);
            return raycaster.ray.intersectPlane(turn.plane, new THREE.Vector3());
        };
        const follow = (event: PointerEvent) => {
            if (event.pointerId !== press.pointerId) return;
            if (target === null) {
                if (Math.hypot(event.clientX - press.clientX, event.clientY - press.clientY) <= CLICK_DRAG_THRESHOLD_PX) return;
                canvas.setPointerCapture(press.pointerId);
                setDragged(joint);
            }
            const point = pointUnder(event);
            if (point) {
                angle += turn.angleBetween(lastPoint, point);
                lastPoint = point;
            }
            target = clampRad(angle, range.minValue, range.maxValue);
            jointMove?.move(range.name, target);
        };
        const finishOwn = (event: PointerEvent) => { if (event.pointerId === press.pointerId) finish(); };

        cancelRef.current = stop;
        if (controls) controls.enableRotate = false;
        canvas.style.cursor = 'grabbing';
        const { signal } = listeners;
        window.addEventListener('pointermove', follow, { signal });
        window.addEventListener('pointerup', finishOwn, { signal });
        window.addEventListener('pointercancel', finishOwn, { signal });
        window.addEventListener('pointerdown', event => { if (!event.isPrimary) stop(); }, { signal });
        window.addEventListener('blur', finish, { signal });
        document.addEventListener('visibilitychange', () => { if (document.hidden) finish(); }, { signal });
    };

    return (
        <group onPointerDown={handlePointerDown}>
            {children}
            {dragged && move && (
                <Html center position={dragged.getWorldPosition(new THREE.Vector3()).toArray()} style={{ pointerEvents: 'none', userSelect: 'none' }} zIndexRange={[20, 0]}>
                    <span
                        style={{
                            position: 'relative',
                            bottom: LABEL_LIFT_PX,
                            fontFamily: 'monospace',
                            fontSize: 11,
                            color,
                            padding: '0 4px',
                            background: 'var(--color-main)',
                            whiteSpace: 'nowrap',
                        }}
                    >
                        {THREE.MathUtils.radToDeg(move.value).toFixed(1)}°
                    </span>
                </Html>
            )}
        </group>
    );
};
