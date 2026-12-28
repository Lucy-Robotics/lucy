/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export interface LucyModule {
    id: string;
    module_type: string;
    description: string;
}

export interface LucyModules {
    modules: LucyModule[];
    installed: string[];
}

/** The page of the prebuilt panel lists what `lucy add` offers. A clone offers the whole catalog. */
export function addableModules<T extends { id: string }>(catalog: T[], addable?: string[]): T[] {
    return addable ? catalog.filter(({ id }) => addable.includes(id)) : catalog;
}

const isModule = (module: unknown): module is LucyModule => {
    const { id, module_type, description } = (module ?? {}) as Record<string, unknown>;
    return typeof id === 'string' && typeof module_type === 'string' && typeof description === 'string';
};

export function parseLucyModules(json: unknown): LucyModules | null {
    if (typeof json !== 'string') return null;
    try {
        const { modules, installed } = JSON.parse(json);
        const valid = Array.isArray(modules) && modules.every(isModule)
            && Array.isArray(installed) && installed.every((id) => typeof id === 'string');
        return valid ? { modules, installed } : null;
    } catch {
        return null;
    }
}
