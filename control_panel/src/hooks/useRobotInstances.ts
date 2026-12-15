/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useState } from 'react';
import type { LucydClient } from '../Services/lucyd/client.ts';
import { fetchInstances, robotModules, robotTemplates, rosbridgePort, rosbridgeWsUrl } from '../Services/lucyd/instances.ts';
import type { InstanceInfo, ModuleInfo } from '../Services/lucyd/types.ts';
import { RosBridgeService } from '../Services/ros/ros.service.ts';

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
 * instance's rosbridge (`ws://<host>:<port>`); with no selection the panel
 * keeps its legacy default rosbridge URL.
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

    // Point the ROS bridge at the selected instance's rosbridge.
    useEffect(() => {
        if (!selected) return;
        const port = rosbridgePort(instances, selected);
        if (port !== undefined) {
            void RosBridgeService.getInstance().connect(rosbridgeWsUrl(port)).catch(() => undefined);
        }
    }, [selected, instances]);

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
