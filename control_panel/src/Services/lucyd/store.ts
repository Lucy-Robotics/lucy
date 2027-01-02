/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { DaemonPhase, LucydEvent, ModuleInfo } from './types.ts';
import type { LucydConnectionStatus } from './client.ts';

/** What the UNITS page shows, as pure data: every transition is a pure function. */
export interface UnitsView {
    status: LucydConnectionStatus;
    phase?: DaemonPhase;
    modules: ModuleInfo[];
    /** lucyd reloaded its manifests: the caller must refetch the list. */
    reloaded: boolean;
    shuttingDown: boolean;
}

export const initialUnitsView: UnitsView = {
    status: 'connecting',
    modules: [],
    reloaded: false,
    shuttingDown: false,
};

export function applyStatus(view: UnitsView, status: LucydConnectionStatus): UnitsView {
    return { ...view, status };
}

/** A fresh list from lucyd clears the reload flag. */
export function applyModules(view: UnitsView, modules: ModuleInfo[]): UnitsView {
    return { ...view, modules, reloaded: false };
}

export function applyEvent(view: UnitsView, event: LucydEvent): UnitsView {
    switch (event.event) {
        case 'state': {
            const modules = view.modules.map((module) => ({
                ...module,
                units: module.units.map((unit) =>
                    unit.name === event.unit ? { ...unit, state: event.state, job: event.job } : unit,
                ),
            }));
            return { ...view, modules };
        }
        case 'reloaded':
            return { ...view, reloaded: true };
        case 'shutting_down':
            return { ...view, shuttingDown: true, phase: 'shutting_down' };
    }
}

/** A state event names a unit the view has never listed: a new instance started, the list is stale. */
export function isUnknownUnitEvent(view: UnitsView, event: LucydEvent): boolean {
    return event.event === 'state' && findUnit(view, event.unit) === undefined;
}

export function findUnit(view: UnitsView, name: string) {
    for (const module of view.modules) {
        const unit = module.units.find((candidate) => candidate.name === name);
        if (unit) return unit;
    }
    return undefined;
}
