/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { bendAngle, clamp, type Point3D } from './geometry.ts';

export type JointLimits = { straight: number; bent: number; weight: number };

export const FINGER_JOINT_LIMITS: readonly JointLimits[] = [
    { straight: 0.15, bent: 0.65, weight: 0.2 },
    { straight: 0.20, bent: 1.80, weight: 0.5 },
    { straight: 0.25, bent: 0.75, weight: 0.3 },
];

export const THUMB_JOINT_LIMITS: readonly JointLimits[] = [
    { straight: 0.25, bent: 0.80, weight: 0.5 },
    { straight: 0.20, bent: 0.50, weight: 0.5 },
    { straight: 0, bent: 1, weight: 0 },
];

export type FingerChain = { tip: Point3D; dip: Point3D; pip: Point3D; mcp: Point3D; wrist: Point3D };

export function fingerJointAngles({ tip, dip, pip, mcp, wrist }: FingerChain): number[] {
    return [bendAngle(tip, dip, pip), bendAngle(dip, pip, mcp), bendAngle(pip, mcp, wrist)];
}

export function weightedFlex(angles: readonly number[], limits: readonly JointLimits[]): number {
    let weighted = 0;
    let totalWeight = 0;
    angles.forEach((angle, j) => {
        const { straight, bent, weight } = limits[j];
        weighted += weight * (clamp(angle, straight, bent) - straight) / (bent - straight);
        totalWeight += weight;
    });
    return totalWeight > 0 ? weighted / totalWeight : 0;
}

export function fingerFlex(finger: FingerChain, limits: readonly JointLimits[]): number {
    return weightedFlex(fingerJointAngles(finger), limits);
}
