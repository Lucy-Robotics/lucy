/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useContext, useEffect, useRef, useState } from 'react';
import { useThree, type ThreeEvent } from '@react-three/fiber';
import type { OrbitControls } from 'three-stdlib';
import * as THREE from 'three';
import type { URDFJoint } from 'urdf-loader';
import type { JointControlState } from '../Constants/robotTypes';
import { clampRad } from '../Utils/actuatorJointMapping';
import { jointTurnOf } from '../Utils/jointTurn';
import { CLICK_DRAG_THRESHOLD_PX, getJointAngle, urdfNameOf } from '../Utils/robotModel.utils';
import { JointMoveContext } from './useJointMove';

export interface JointDragOptions {
    isControlOn: boolean;
    joints?: JointControlState[];
    onJointValueChange?: (name: string, value: number) => void;
    onDraggingChange?: (isDragging: boolean) => void;
}

export function useJointDrag(
    draggable: THREE.Object3D | null,
    { isControlOn, joints, onJointValueChange, onDraggingChange }: JointDragOptions,
) {
    const get = useThree(state => state.get);
    const jointMove = useContext(JointMoveContext);
    const [dragged, setDragged] = useState<URDFJoint | null>(null);
    const cancelRef = useRef<(() => void) | null>(null);
    const isDraggedLost = dragged !== null && !joints?.some(({ name }) => name === urdfNameOf(dragged));

    useEffect(() => () => cancelRef.current?.(), [draggable, isControlOn, isDraggedLost]);

    const startDrag = (press: ThreeEvent<PointerEvent>, joint: URDFJoint, grabbed = press.point) => {
        const isCameraGesture = !press.isPrimary || press.button !== 0 || press.shiftKey || press.ctrlKey || press.metaKey;
        const range = joints?.find(({ name }) => name === urdfNameOf(joint));
        if (!isControlOn || isCameraGesture || !range) return;

        const canvas = get().gl.domElement;
        const controls = get().controls as OrbitControls | null;
        const turn = jointTurnOf(joint, grabbed, press.ray.direction);
        const raycaster = new THREE.Raycaster();
        const listeners = new AbortController();
        let angle = getJointAngle(joint);
        let lastPoint = grabbed.clone();
        let target: number | null = null;

        const stop = () => {
            listeners.abort();
            cancelRef.current = null;
            if (controls) controls.enableRotate = true;
            canvas.style.cursor = 'auto';
            if (target === null) return;
            setDragged(null);
            onDraggingChange?.(false);
            jointMove?.release();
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
                onDraggingChange?.(true);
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

    return { dragged, startDrag };
}
