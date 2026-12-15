/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export interface RobotList {
    active: string;
    available: string[];
}

const ROBOT_LABELS: Record<string, string> = {
    inmoov_urdf: 'InMoov',
    inmoov_i2_urdf: 'InMoov i2',
    marty_urdf: 'Marty',
    reachy_mini_so101_humanoid_urdf: 'Reachy Humanoid',
    so_arm101_urdf: 'SO-ARM101',
    unitree_g1_urdf: 'Unitree G1',
    unitree_r1_urdf: 'Unitree R1',
    zeroth_bridge_urdf: 'Zeroth BRIDGE',
};

export const robotLabel = (robotPackage: string): string => ROBOT_LABELS[robotPackage] ?? robotPackage;

// shortcut: the supply limit lives here until we decide where robot power limits belong.
const ROBOT_MAX_CURRENT_A: Record<string, number> = {
    so_arm101_urdf: 3,
};

/** Current the robot's supply can give, in A, or null when the robot sets none. */
export const robotMaxCurrent = (robotPackage: string): number | null => ROBOT_MAX_CURRENT_A[robotPackage] ?? null;

/** Total current of the servos when it is over the robot's limit, else null. */
export function overCurrent(currents: ReadonlyMap<string, number>, maxAmps: number | null): number | null {
    if (maxAmps === null) return null;
    let total = 0;
    for (const amps of currents.values()) total += amps;
    return total > maxAmps ? total : null;
}

export function parseRobotList(json: unknown): RobotList | null {
    if (typeof json !== 'string') return null;
    try {
        const { active, available } = JSON.parse(json);
        const isNameList = Array.isArray(available) && available.every((name) => typeof name === 'string');
        return typeof active === 'string' && isNameList ? { active, available } : null;
    } catch {
        return null;
    }
}
