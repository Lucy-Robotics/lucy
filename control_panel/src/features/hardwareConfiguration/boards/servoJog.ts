/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { JointStateHandler } from '../../../Services/ros/handlers/JointState.handler.ts';

const toRad = (deg: number) => (deg * Math.PI) / 180;

export function commandServoAngle(urdfJoint: string, deg: number, durationMs: number): boolean {
    const handler = JointStateHandler.getInstance();
    if (!handler.getJointMeta(urdfJoint)) return false;
    const rad = toRad(deg);
    handler.publishJointStates(
        [
            {
                name: urdfJoint,
                currentValue: rad,
                targetValue: rad,
                minValue: 0,
                maxValue: Math.PI * 2,
                type: 'revolute',
                category: undefined,
            },
        ],
        durationMs,
    );
    return true;
}
