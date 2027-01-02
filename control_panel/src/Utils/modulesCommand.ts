/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export interface ModuleChoice {
    available: string[];
    supported: string[];
}

export interface ModuleChanges {
    add: string[];
    remove: string[];
}

export function moduleChanges(modules: ModuleChoice, wanted: ReadonlySet<string>): ModuleChanges {
    return {
        add: modules.supported.filter((id) => wanted.has(id) && !modules.available.includes(id)),
        remove: modules.available.filter((id) => modules.supported.includes(id) && !wanted.has(id)),
    };
}

export function modulesCommand({ add, remove }: ModuleChanges): string[] {
    return [
        ...(add.length > 0 ? [`lucy add ${add.join(' ')}`] : []),
        ...(remove.length > 0 ? [`lucy remove ${remove.join(' ')}`] : []),
    ];
}
