/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { LucydClient } from '../Services/lucyd/client.ts';
import { fetchInstances, robotModules, robotTemplates, apiPort, apiWsUrl } from '../Services/lucyd/instances.ts';
import type { InstanceInfo, ModuleInfo } from '../Services/lucyd/types.ts';
import { getDefaultRosUrl, isConnectionCancelled, RosService } from '../Services/ros/ros.service.ts';

/** Delay between attempts while the instance's lucy_api is not up yet. */
const CONNECT_RETRY_MS = 2000;

export interface RobotInstances {
    instances: InstanceInfo[];
    /** lucyd answered once: an empty list then means that no robot runs. */
    isListed: boolean;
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
 * instance's lucy_api (through the `/api-port/<port>/ros` proxy), without
 * remembering it; with no selection (or once the instance is gone) the panel goes
 * back to its default lucy_api URL.
 */
export function useRobotInstances(client: LucydClient | null, connected: boolean, modules: ModuleInfo[]): RobotInstances {
    const [instances, setInstances] = useState<InstanceInfo[]>([]);
    const [isListed, setIsListed] = useState(false);
    const [selected, setSelected] = useState<string | undefined>(undefined);
    const [error, setError] = useState<string | undefined>(undefined);

    const refresh = useCallback(async () => {
        if (!client) return;
        try {
            setInstances(await fetchInstances(client));
            setError(undefined);
        } catch (err) {
            setError(err instanceof Error ? err.message : String(err));
        } finally {
            setIsListed(true);
        }
    }, [client]);

    // lucyd rejects requests until the handshake is done, so load the list once
    // connected, and again after every reconnection.
    useEffect(() => {
        if (connected) void refresh();
    }, [refresh, connected]);

    // Keep the selection valid: an instance that disappeared is dropped. One just
    // started from the robot menu is selected before lucyd lists it, so only an
    // instance that was listed once counts as gone.
    const selectedListed = useRef(false);
    const select = useCallback((instance: string | undefined) => {
        selectedListed.current = false;
        setSelected(instance);
    }, []);
    useEffect(() => {
        if (!selected) return;
        if (instances.some((entry) => entry.instance === selected)) {
            selectedListed.current = true;
        } else if (selectedListed.current) {
            selectedListed.current = false;
            setSelected(undefined);
        }
    }, [instances, selected]);

    // Depend on the port, not on the whole list: refreshing the instances must not
    // reconnect the bridge when nothing changed.
    const port = useMemo(() => (selected ? apiPort(instances, selected) : undefined), [instances, selected]);
    const onInstance = useRef(false);

    // Point the ROS bridge at the selected instance's lucy_api, and back to the
    // default one when there is none any more.
    useEffect(() => {
        let cancelled = false;
        const bridge = RosService.getInstance();
        const report = (err: unknown) => {
            if (!cancelled && !isConnectionCancelled(err)) setError(err instanceof Error ? err.message : String(err));
        };
        let retry: ReturnType<typeof setTimeout> | undefined;
        let connectedToInstance = false;
        if (port !== undefined) {
            onInstance.current = true;
            connectedToInstance = true;
            const url = apiWsUrl(port);
            // The instance's lucy_api may still be starting: keep trying until the
            // first connection, then leave drops to the panel's auto-connect setting.
            const attempt = () => {
                bridge.connect(url, { persist: false }).then(
                    () => {
                        if (!cancelled) setError(undefined);
                    },
                    (err: unknown) => {
                        if (isConnectionCancelled(err)) return;
                        report(err);
                        if (!cancelled) retry = setTimeout(attempt, CONNECT_RETRY_MS);
                    },
                );
            };
            attempt();
        } else if (onInstance.current) {
            onInstance.current = false;
            bridge.connect(getDefaultRosUrl(), { persist: false }).catch(report);
        }
        return () => {
            cancelled = true;
            clearTimeout(retry);
            // Close this instance's bridge, or a connect still probing or dialling, so it
            // cannot win over the next selection and leave the panel on the wrong lucy_api.
            if (connectedToInstance) bridge.disconnect();
        };
    }, [port]);

    return {
        instances,
        isListed,
        selected,
        error,
        templates: robotTemplates(modules),
        robots: robotModules(modules),
        refresh,
        select,
    };
}
