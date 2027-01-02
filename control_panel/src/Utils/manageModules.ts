/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import catalog from 'virtual:lucy-catalog';
import { robotLabel } from './robotPackages.ts';
import type { RobotList } from './robotPackages.ts';
import { backendLabel } from './backendSwitchMenu.ts';
import type { LucyModules } from './lucyModules.ts';
import type { ModuleChoice } from './modulesCommand.ts';

export interface ManagedModules {
    kind: string;
    modules: ModuleChoice;
    label?: (id: string) => string;
    descriptions?: Record<string, string>;
    locked?: Record<string, string>;
    createCommand?: string;
}

const BACKENDS = new Set(catalog.filter(({ module_type }) => module_type === 'backend').map(({ id }) => id));

export const moduleLabel = (id: string): string => (BACKENDS.has(id) ? backendLabel(id) : robotLabel(id));

const ofType = (catalog: LucyModules | null, type: string) => (catalog?.modules ?? []).filter((m) => m.module_type === type);

export const robotModules = (robots: RobotList): ManagedModules => ({
    kind: 'robot',
    modules: robots,
    label: (id) => robotLabel(id, robots.names),
    locked: { [robots.active]: 'Lucy runs on this robot: switch to another one to remove it' },
    createCommand: 'lucy new robot my_arm',
});

export function addonModules(catalog: LucyModules | null): ManagedModules {
    const addons = ofType(catalog, 'addon');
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

export function backendModules(catalog: LucyModules | null, active: string, installed: string[]): ManagedModules {
    const modules = ofType(catalog, 'backend').map((m) => m.id);
    const builtIn = installed.filter((id) => !modules.includes(id));
    return {
        kind: 'backend',
        modules: { supported: [...builtIn, ...modules], available: installed },
        label: backendLabel,
        locked: {
            [active]: 'Lucy runs on this backend: switch to another one to remove it',
            ...Object.fromEntries(builtIn.map((id) => [id, 'Built into Lucy core: it cannot be removed'])),
        },
    };
}
