/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export interface RobotList {
    active: string;
    available: string[];
    supported: string[];
}

const ROBOT_LABELS: Record<string, string> = {
    inmoov_urdf: 'InMoov',
    inmoov_i2_urdf: 'InMoov i2',
    marty_urdf: 'Marty',
    reachy_mini_so101_humanoid_urdf: 'Reachy Humanoid',
    robocar_urdf: 'Robocar',
    so_arm101_urdf: 'SO-ARM101',
    unitree_g1_urdf: 'Unitree G1',
    unitree_r1_urdf: 'Unitree R1',
    zeroth_bridge_urdf: 'Zeroth BRIDGE',
};

export const robotLabel = (robotPackage: string): string => ROBOT_LABELS[robotPackage] ?? robotPackage;

// shortcut: 5 A is the stock SO-101 supply, not the user's; derive it from the hardware the user declares once Lucy has its catalogue of supported hardware.
const ROBOT_MAX_CURRENT_A: Record<string, number> = {
    so_arm101_urdf: 5,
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

const isNameList = (names: unknown): names is string[] =>
    Array.isArray(names) && names.every((name) => typeof name === 'string');

export function parseRobotList(json: unknown): RobotList | null {
    if (typeof json !== 'string') return null;
    try {
        const { active, available, supported = [] } = JSON.parse(json);
        const valid = typeof active === 'string' && isNameList(available) && isNameList(supported);
        return valid ? { active, available, supported } : null;
    } catch {
        return null;
    }
}
