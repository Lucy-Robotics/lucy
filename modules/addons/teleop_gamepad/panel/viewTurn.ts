/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Vector3 } from 'three';
import { savedCamera } from '@panel/Utils/camera.utils.ts';
import type { ActionInfo } from './bindings.ts';

const UP = new Vector3(0, 0, 1);
const FROM_ABOVE = 1e-7;

function angleToView(actions: ActionInfo[]): number | null {
    const forward = actions.find(({ action }) => action === 'forward');
    if (!forward?.along || !forward.mm_per_s) return null;
    const own = new Vector3();
    own[forward.along] = forward.mm_per_s;
    const away = new Vector3(...savedCamera.target).sub(new Vector3(...savedCamera.position)).normalize();
    if (!(Math.hypot(away.x, away.z) > FROM_ABOVE)) return null;
    return Math.atan2(-away.z, away.x) - Math.atan2(own.y, own.x);
}

export function viewTurn() {
    let angle = 0;
    let isMoving = false;

    return {
        apply(velocity: Vector3, actions: ActionInfo[]): Vector3 {
            const wasMoving = isMoving;
            isMoving = velocity.x !== 0 || velocity.y !== 0;
            if (isMoving && !wasMoving) angle = angleToView(actions) ?? angle;
            return velocity.applyAxisAngle(UP, angle);
        },
        release() {
            isMoving = false;
        },
    };
}
