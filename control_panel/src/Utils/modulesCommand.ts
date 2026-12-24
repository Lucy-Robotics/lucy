/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export interface ModuleChoice {
    available: string[];
    supported: string[];
}

export function modulesCommand(modules: ModuleChoice, wanted: ReadonlySet<string>): string[] {
    const add = modules.supported.filter((id) => wanted.has(id) && !modules.available.includes(id));
    const remove = modules.available.filter((id) => modules.supported.includes(id) && !wanted.has(id));
    return [
        ...(add.length > 0 ? [`lucy add ${add.join(' ')}`] : []),
        ...(remove.length > 0 ? [`lucy remove ${remove.join(' ')}`] : []),
    ];
}
