/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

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
