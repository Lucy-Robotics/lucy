/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { LucydClient } from '../Services/lucyd/client.ts';
import { fetchInstances, robotModules, robotTemplates, rosbridgePort, rosbridgeWsUrl } from '../Services/lucyd/instances.ts';
import type { InstanceInfo, ModuleInfo } from '../Services/lucyd/types.ts';
import { getDefaultRosUrl, RosBridgeService } from '../Services/ros/ros.service.ts';

export interface RobotInstances {
    instances: InstanceInfo[];
    selected?: string;
    error?: string;
    templates: { module: string; template: string }[];
    robots: string[];
    refresh: () => Promise<void>;
    select: (instance: string | undefined) => void;
}

/**
 * Multi-robot state for the panel: the running lucyd instances and the
 * selected one. Selecting an instance points the ROS bridge service at that
 * instance's rosbridge (through the `/rosbridge-port/<port>` proxy), without
 * remembering it; with no selection (or once the instance is gone) the panel goes
 * back to its default rosbridge URL.
 */
export function useRobotInstances(client: LucydClient | null, connected: boolean, modules: ModuleInfo[]): RobotInstances {
    const [instances, setInstances] = useState<InstanceInfo[]>([]);
    const [selected, setSelected] = useState<string | undefined>(undefined);
    const [error, setError] = useState<string | undefined>(undefined);

    const refresh = useCallback(async () => {
        if (!client) return;
        try {
            setInstances(await fetchInstances(client));
            setError(undefined);
        } catch (err) {
            setError(err instanceof Error ? err.message : String(err));
        }
    }, [client]);

    // lucyd rejects requests until the handshake is done, so load the list once
    // connected, and again after every reconnection.
    useEffect(() => {
        if (connected) void refresh();
    }, [refresh, connected]);

    // Keep the selection valid: an instance that disappeared is dropped.
    useEffect(() => {
        if (selected && !instances.some((entry) => entry.instance === selected)) {
            setSelected(undefined);
        }
    }, [instances, selected]);

    // Depend on the port, not on the whole list: refreshing the instances must not
    // reconnect the bridge when nothing changed.
    const port = useMemo(() => (selected ? rosbridgePort(instances, selected) : undefined), [instances, selected]);
    const onInstance = useRef(false);

    // Point the ROS bridge at the selected instance's rosbridge, and back to the
    // default one when there is none any more.
    useEffect(() => {
        let cancelled = false;
        const bridge = RosBridgeService.getInstance();
        const report = (err: unknown) => {
            if (!cancelled) setError(err instanceof Error ? err.message : String(err));
        };
        if (port !== undefined) {
            onInstance.current = true;
            bridge.connect(rosbridgeWsUrl(port), { persist: false }).catch(report);
        } else if (onInstance.current) {
            onInstance.current = false;
            bridge.connect(getDefaultRosUrl()).catch(report);
        }
        return () => {
            cancelled = true;
        };
    }, [port]);

    return {
        instances,
        selected,
        error,
        templates: robotTemplates(modules),
        robots: robotModules(modules),
        refresh,
        select: setSelected,
    };
}
