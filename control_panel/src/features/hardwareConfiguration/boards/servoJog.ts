/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { JointStateHandler } from '../../../Services/ros/handlers/JointState.handler.ts';
import type { ActuatorMapping } from '../../../Utils/actuatorJointMapping.ts';
import { handlerValueFor } from './servoJogMath.ts';

export function commandServoAngle(
    urdfJoint: string,
    deg: number,
    durationMs: number,
    rowMapping: ActuatorMapping,
): boolean {
    const handler = JointStateHandler.getInstance();
    const meta = handler.getJointMeta(urdfJoint);
    if (!meta) return false;
    const rad = handlerValueFor(deg, rowMapping, meta.mapping);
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
