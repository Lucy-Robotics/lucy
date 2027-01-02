/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { JointControlState } from '../Constants/robotTypes.ts';

/** Per-actuator calibration between servo radians and URDF joint commands. */
export interface ActuatorMapping {
  offsetRad: number;
  direction: number;
  scale: number;
}

export const DEFAULT_ACTUATOR_MAPPING: ActuatorMapping = {
  offsetRad: 0,
  direction: 1,
  scale: 1,
};

/** joint_rad = (servo_rad - offset_rad) * direction * scale */
export function servoRadToJointRad(servoRad: number, mapping: ActuatorMapping): number {
  return (servoRad - mapping.offsetRad) * mapping.direction * mapping.scale;
}

export function clampRad(value: number, minRad: number, maxRad: number): number {
  return Math.min(Math.max(value, minRad), maxRad);
}

/** The value that Reset sends to a joint: its default, or 0, kept within its limits. */
export function restValueOf({ restValue, minValue, maxValue }: Pick<JointControlState, 'restValue' | 'minValue' | 'maxValue'>): number {
  return clampRad(restValue ?? 0, minValue, maxValue);
}
