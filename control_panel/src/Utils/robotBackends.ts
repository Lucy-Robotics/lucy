/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ModuleSizes } from './moduleSizes.ts';

export interface RobotAndBackend {
    robot: string;
    backend: string;
}

export interface InstalledModules {
    robots: string[];
    backends: string[];
    sizes: ModuleSizes;
    tags?: Record<string, string[]>;
}

export const hasNoPhysics = (backend: string, { tags }: InstalledModules): boolean => !!tags?.[backend]?.includes('no-physics');

export function missingModules({ robot, backend }: RobotAndBackend, { robots, backends, sizes }: InstalledModules): string[] | null {
    const pair = sizes[backend]?.robots?.[robot];
    if (pair === null) return null;
    const unlisted = [...(robots.includes(robot) ? [] : [robot]), ...(backends.includes(backend) ? [] : [backend])];
    return [...new Set([...unlisted, ...(pair?.missing ?? [])])];
}

export function otherUsers({ robot, backend }: RobotAndBackend, installed: InstalledModules): string[] {
    return installed.robots.filter((id) => id !== robot && missingModules({ robot: id, backend }, installed)?.length === 0);
}
