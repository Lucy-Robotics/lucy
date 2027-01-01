/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { LucydClient } from '../Services/lucyd/client.ts';
import { apiPort } from '../Services/lucyd/instances.ts';
import { runningRobot, type RunningRobot } from '../Services/lucyd/launch.ts';
import { applyEvent, initialUnitsView, isUnknownUnitEvent } from '../Services/lucyd/store.ts';
import type { LucydConnectionStatus } from '../Services/lucyd/client.ts';
import type { ModuleInfo } from '../Services/lucyd/types.ts';
import { useIsAnotherLucy } from '../hooks/useIsAnotherLucy.ts';
import { useRobotInstances, type RobotInstances } from '../hooks/useRobotInstances.ts';
import { useModuleUpdate, type ModuleUpdate } from '../hooks/useModuleUpdate.ts';
import { useRosConnection } from '../hooks/useRosConnection.hook.ts';

/** Quiet delay before refetching the unit list after `state` events for unknown units. */
const UNKNOWN_UNIT_REFETCH_MS = 200;

export interface RobotInstancesValue extends RobotInstances {
    /** The provider's lucyd client; null before the first mount. */
    client: LucydClient | null;
    status: LucydConnectionStatus;
    /** lucyd has neither answered nor failed yet: whether a robot runs is unknown. */
    isAsking: boolean;
    /** Lucy was told to stop or said that it closes, and neither lucyd nor a robot answers any more. */
    isClosed: boolean;
    /** Lucy was told to stop: once nothing answers, it is closed rather than unreachable. */
    expectClose: () => void;
    modules: ModuleInfo[];
    running: RunningRobot | null;
    /** The robot that answers is not the one lucyd runs; null until it is known. */
    isAnotherLucy: boolean | null;
    /** Asks lucyd again, for the units no event has told yet; `modules` holds the answer by then. */
    reloadModules: () => Promise<ModuleInfo[]>;
    /** Here and not in the control page: an update goes on when the user opens another page. */
    moduleUpdate: ModuleUpdate;
}

/** Without a provider (isolated renders) there is no instance: pages keep the default lucy_api path. */
const NO_INSTANCES: RobotInstancesValue = {
    instances: [],
    isListed: false,
    templates: [],
    robots: [],
    refresh: async () => undefined,
    select: () => undefined,
    client: null,
    status: 'unreachable',
    isAsking: false,
    isClosed: false,
    expectClose: () => undefined,
    modules: [],
    running: null,
    isAnotherLucy: false,
    reloadModules: async () => [],
    moduleUpdate: { isUpdating: false, running: null, problem: [], isDone: false, update: async () => undefined },
};

const RobotInstancesContext = createContext<RobotInstancesValue>(NO_INSTANCES);

/**
 * Owns the multi-robot state for the whole panel, so the active instance picked
 * on one page is the one every page sees. It keeps its own lucyd client and
 * refreshes the instance list on lucyd state changes.
 */
export const RobotInstancesProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
    const [client, setClient] = useState<LucydClient | null>(null);
    const [status, setStatus] = useState<LucydConnectionStatus>('connecting');
    const [hasFailed, setHasFailed] = useState(false);
    const [isClosing, setIsClosing] = useState(false);
    const { isConnected } = useRosConnection();
    const [modules, setModules] = useState<ModuleInfo[]>([]);
    // Mirror of `modules`, readable from the event handler without a state updater.
    const modulesRef = useRef<ModuleInfo[]>([]);
    const refreshRef = useRef<() => Promise<void>>(async () => undefined);
    const reloadRef = useRef<() => Promise<ModuleInfo[]>>(async () => []);

    useEffect(() => {
        const next = new LucydClient();
        const commitModules = (list: ModuleInfo[]) => {
            modulesRef.current = list;
            setModules(list);
        };
        // Overlapping fetches (reloaded plus the unknown-unit timer) can resolve out of
        // order: an older answer never replaces a newer one.
        let listSeq = 0;
        let committedSeq = 0;
        let stopped = false;
        const reloadModules = async () => {
            const seq = ++listSeq;
            const reply = await next.request({ cmd: 'list' });
            if (!stopped && seq > committedSeq && reply.kind === 'modules') {
                committedSeq = seq;
                commitModules(reply.modules);
            }
            return modulesRef.current;
        };
        reloadRef.current = reloadModules;
        // A failure is surfaced by useRobotInstances through the instances request.
        const loadModules = () => reloadModules().catch(() => undefined);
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
            if (value === 'connected') {
                setIsClosing(false);
                void loadModules();
            }
            if (value === 'unreachable') setHasFailed(true);
        });
        next.onEvent((event) => {
            if (event.event === 'shutting_down') setIsClosing(true);
            if (event.event === 'reloaded') void loadModules();
            // Keep unit states live: the control page waits for them.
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

    useEffect(() => {
        if (isConnected) setIsClosing(false);
    }, [isConnected]);
    const reloadModules = useCallback(() => reloadRef.current(), []);
    const expectClose = useCallback(() => setIsClosing(true), []);
    const isClosed = isClosing && status !== 'connected' && !isConnected;

    const robots = useRobotInstances(client, status === 'connected', modules);
    refreshRef.current = robots.refresh;
    const moduleUpdate = useModuleUpdate(client, modules);

    const { instances, selected, select } = robots;
    useEffect(() => {
        if (selected) return;
        const reachable = instances.find(({ instance }) => apiPort(instances, instance) !== undefined);
        if (reachable) select(reachable.instance);
    }, [instances, selected, select]);

    const running = useMemo(() => runningRobot(modules, instances, selected), [modules, instances, selected]);
    const isAsking = !robots.isListed && !hasFailed;
    const isAnotherLucy = useIsAnotherLucy({ status, isAsking, modules, instances, running, selected });

    return (
        <RobotInstancesContext.Provider value={{ ...robots, client, status, isAsking, isClosed, expectClose, modules, running, isAnotherLucy, reloadModules, moduleUpdate }}>
            {children}
        </RobotInstancesContext.Provider>
    );
};

export function useRobotInstancesContext(): RobotInstancesValue {
    return useContext(RobotInstancesContext);
}
