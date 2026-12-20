/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import {
    jointRadToServoRad,
    servoRadToJointRad,
    type ActuatorMapping,
} from '../../../Utils/actuatorJointMapping.ts';

const toRad = (deg: number) => (deg * Math.PI) / 180;

export function handlerValueFor(servoDeg: number, rowMapping: ActuatorMapping, handlerMapping: ActuatorMapping): number {
    const jointRad = servoRadToJointRad(toRad(servoDeg), rowMapping);
    return jointRadToServoRad(jointRad, handlerMapping);
}
