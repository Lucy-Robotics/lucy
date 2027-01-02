/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import catalog from 'virtual:lucy-catalog';
import { robotLabel } from './robotPackages.ts';
import { backendLabel } from './backendSwitchMenu.ts';
import type { LucyModules } from './lucyModules.ts';
import type { ModuleChoice } from './modulesCommand.ts';

export interface ManagedModules {
    kind: string;
    modules: ModuleChoice;
    descriptions?: Record<string, string>;
    createCommand?: string;
}

const BACKENDS = new Set(catalog.filter(({ module_type }) => module_type === 'backend').map(({ id }) => id));

export const moduleLabel = (id: string): string => (BACKENDS.has(id) ? backendLabel(id) : robotLabel(id));

export const supportedBackends = (installed: string[]): string[] => [...new Set([...installed, ...BACKENDS])].sort();

export function addonModules(catalog: LucyModules | null): ManagedModules {
    const addons = (catalog?.modules ?? []).filter((m) => m.module_type === 'addon');
    const installed = catalog?.installed ?? [];
    return {
        kind: 'addon',
        modules: {
            supported: addons.map((m) => m.id),
            available: addons.filter((m) => installed.includes(m.id)).map((m) => m.id),
        },
        descriptions: Object.fromEntries(addons.map((m) => [m.id, m.description])),
        createCommand: 'lucy new addon my_button',
    };
}
