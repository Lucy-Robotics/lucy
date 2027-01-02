/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import catalog from 'virtual:lucy-catalog';

export type RobotNames = Record<string, string>;

export interface RobotList {
    active: string;
    available: string[];
    supported: string[];
    names: RobotNames;
}

export const robotChoices = ({ available, supported }: RobotList): number => (
    available.length > 1 || supported.length > 0 ? available.length : 0
);

const BUILT_IN_NAMES = new Map(catalog.map(({ id, name }) => [id, name]));

export const robotLabel = (robotPackage: string, names: RobotNames = {}): string =>
    names[robotPackage] ?? BUILT_IN_NAMES.get(robotPackage) ?? robotPackage;

export const moduleNames = (modules: { id: string; name?: string }[]): RobotNames =>
    Object.fromEntries(modules.flatMap(({ id, name }) => (name ? [[id, name]] : [])));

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

const parseNames = (names: unknown): RobotNames =>
    Object.fromEntries(Object.entries(names ?? {}).filter((entry): entry is [string, string] => typeof entry[1] === 'string'));

export function parseRobotList(json: unknown): RobotList | null {
    if (typeof json !== 'string') return null;
    try {
        const { active, available, supported = [], names } = JSON.parse(json);
        const valid = typeof active === 'string' && isNameList(available) && isNameList(supported);
        return valid ? { active, available, supported, names: parseNames(names) } : null;
    } catch {
        return null;
    }
}
