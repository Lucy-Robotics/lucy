/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { RobotList } from './robotPackages.ts';

export function robotModulesCommand(robots: RobotList, wanted: ReadonlySet<string>): string[] {
    const add = robots.supported.filter((robot) => wanted.has(robot) && !robots.available.includes(robot));
    const remove = robots.available.filter((robot) => robots.supported.includes(robot) && !wanted.has(robot));
    return [
        ...(add.length > 0 ? [`lucy add ${add.join(' ')}`] : []),
        ...(remove.length > 0 ? [`lucy remove ${remove.join(' ')}`] : []),
    ];
}
