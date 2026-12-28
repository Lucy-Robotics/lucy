/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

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
    /** Those the prebuilt Lucy does not have. */
    fromSource?: string[];
}

const ofType = (catalog: LucyModules | null, type: string) => (catalog?.modules ?? []).filter((m) => m.module_type === type);

const lockAll = (ids: string[], reason: string) => Object.fromEntries(ids.map((id) => [id, reason]));

/** The prebuilt Lucy can neither remove the modules it comes with, nor download those that need its source code. */
function prebuiltLimits(catalog: LucyModules | null, type: string) {
    const { addable, installed = [] } = catalog ?? {};
    const fixed = addable ? ofType(catalog, type).map((m) => m.id).filter((id) => !addable.includes(id)) : [];
    const fromSource = fixed.filter((id) => !installed.includes(id));
    return {
        fromSource,
        locked: {
            ...lockAll(fixed, 'Comes with Lucy'),
            ...lockAll(fromSource, 'lucy install --dev replaces this Lucy and keeps your modules'),
        },
    };
}

export function robotModules(robots: RobotList, catalog: LucyModules | null): ManagedModules {
    const { fromSource, locked } = prebuiltLimits(catalog, 'robot');
    return {
        kind: 'robot',
        modules: robots,
        label: (id) => robotLabel(id, robots.names),
        fromSource,
        locked: { [robots.active]: 'Lucy runs on this robot: switch to another one to remove it', ...locked },
    };
}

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
        ...prebuiltLimits(catalog, 'addon'),
    };
}

export function backendModules(catalog: LucyModules | null, active: string, installed: string[]): ManagedModules {
    const modules = ofType(catalog, 'backend').map((m) => m.id);
    const builtIn = installed.filter((id) => !modules.includes(id));
    const { fromSource, locked } = prebuiltLimits(catalog, 'backend');
    return {
        kind: 'backend',
        modules: { supported: [...builtIn, ...modules], available: installed },
        label: backendLabel,
        fromSource,
        locked: {
            [active]: 'Lucy runs on this backend: switch to another one to remove it',
            ...lockAll(builtIn, 'Built into Lucy core: it cannot be removed'),
            ...locked,
        },
    };
}
