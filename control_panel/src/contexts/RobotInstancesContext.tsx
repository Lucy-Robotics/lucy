/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { createContext, useContext, useEffect, useRef, useState } from 'react';
import { LucydClient } from '../Services/lucyd/client.ts';
import { applyEvent, initialUnitsView, isUnknownUnitEvent } from '../Services/lucyd/store.ts';
import type { LucydConnectionStatus } from '../Services/lucyd/client.ts';
import type { ModuleInfo } from '../Services/lucyd/types.ts';
import { useRobotInstances, type RobotInstances } from '../hooks/useRobotInstances.ts';

/** Quiet delay before refetching the unit list after `state` events for unknown units. */
const UNKNOWN_UNIT_REFETCH_MS = 200;

interface RobotInstancesValue extends RobotInstances {
    /** The provider's lucyd client; null before the first mount. */
    client: LucydClient | null;
    status: LucydConnectionStatus;
    modules: ModuleInfo[];
}

/** Without a provider (isolated renders) there is no instance: pages keep the default lucy_api path. */
const NO_INSTANCES: RobotInstancesValue = {
    instances: [],
    templates: [],
    robots: [],
    refresh: async () => undefined,
    select: () => undefined,
    client: null,
    status: 'unreachable',
    modules: [],
};

const RobotInstancesContext = createContext<RobotInstancesValue>(NO_INSTANCES);

/**
 * Owns the multi-robot state for the whole panel, so the active instance picked
 * on one page (Units, Control) is the one every page sees. It keeps its own lucyd
 * client, separate from the Units page's one, and refreshes the instance list on
 * lucyd state changes.
 */
export const RobotInstancesProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
    const [client, setClient] = useState<LucydClient | null>(null);
    const [status, setStatus] = useState<LucydConnectionStatus>('connecting');
    const [modules, setModules] = useState<ModuleInfo[]>([]);
    // Mirror of `modules`, readable from the event handler without a state updater.
    const modulesRef = useRef<ModuleInfo[]>([]);
    const refreshRef = useRef<() => Promise<void>>(async () => undefined);

    useEffect(() => {
        const next = new LucydClient();
        const commitModules = (list: ModuleInfo[]) => {
            modulesRef.current = list;
            setModules(list);
        };
        // Overlapping fetches (reloaded plus the unknown-unit timer) can resolve out of
        // order: only the latest request may commit.
        let listSeq = 0;
        let stopped = false;
        const loadModules = async () => {
            const seq = ++listSeq;
            try {
                const reply = await next.request({ cmd: 'list' });
                if (!stopped && seq === listSeq && reply.kind === 'modules') commitModules(reply.modules);
            } catch {
                // Surfaced by useRobotInstances through the instances request.
            }
        };
        // lucyd only emits `reloaded` on the reload command: the units of a newly
        // started instance show up through `state` events for names we do not know.
        // A burst of those (one per unit) triggers a single refetch.
        let unknownTimer: ReturnType<typeof setTimeout> | undefined;
        const loadModulesSoon = () => {
            if (unknownTimer !== undefined) return;
            unknownTimer = setTimeout(() => {
                unknownTimer = undefined;
                void loadModules();
            }, UNKNOWN_UNIT_REFETCH_MS);
        };
        next.onStatusChange((value) => {
            setStatus(value);
            if (value === 'connected') void loadModules();
        });
        next.onEvent((event) => {
            if (event.event === 'reloaded') void loadModules();
            // Keep unit states live: the control page's start-up screen reads them.
            if (event.event === 'state') {
                const view = { ...initialUnitsView, modules: modulesRef.current };
                if (isUnknownUnitEvent(view, event)) loadModulesSoon();
                commitModules(applyEvent(view, event).modules);
            }
            if (event.event === 'state' || event.event === 'reloaded') void refreshRef.current();
        });
        setClient(next);
        void next.start().catch(() => undefined);
        return () => {
            stopped = true;
            clearTimeout(unknownTimer);
            next.stop();
            setClient(null);
        };
    }, []);

    const robots = useRobotInstances(client, status === 'connected', modules);
    refreshRef.current = robots.refresh;

    // The first time instances show up, work on one of them rather than on a
    // default lucy_api that may not exist. Clearing the choice afterwards sticks.
    const autoSelected = useRef(false);
    const { instances, selected, select } = robots;
    useEffect(() => {
        if (autoSelected.current || instances.length === 0) return;
        autoSelected.current = true;
        if (!selected) select(instances[0].instance);
    }, [instances, selected, select]);

    return (
        <RobotInstancesContext.Provider value={{ ...robots, client, status, modules }}>
            {children}
        </RobotInstancesContext.Provider>
    );
};

export function useRobotInstancesContext(): RobotInstancesValue {
    return useContext(RobotInstancesContext);
}
