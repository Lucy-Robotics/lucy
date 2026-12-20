/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useState } from 'react';
import { type ConnectionStatus, isConnectionCancelled, RosService } from "../Services/ros/ros.service.ts";

interface UseRosConnectionReturn {
    connectionStatus: ConnectionStatus;
    isConnected: boolean;
    isConnecting: boolean;
    isDisconnected: boolean;
    currentUrl: string;
    connect: (url: string, options?: { persist?: boolean }) => Promise<void>;
    disconnect: () => void;
}

export function useRosConnection(): UseRosConnectionReturn {
    const rosService = RosService.getInstance();
    const [connectionStatus, setConnectionStatus] = useState<ConnectionStatus>(rosService.connectionStatus);
    const [currentUrl, setCurrentUrl] = useState<string>(rosService.currentUrl);

    useEffect(() => {
        setCurrentUrl(rosService.currentUrl);
        return rosService.onUrlChange(setCurrentUrl);
    }, [rosService]);

    useEffect(() => {
        setConnectionStatus(rosService.connectionStatus);

        return rosService.onStatusChange((status) => {
            setConnectionStatus(status);
        });
    }, [rosService]);

    const connect = useCallback(async (url: string, options?: { persist?: boolean }) => {
        try {
            await rosService.connect(url, options);
        } catch (error) {
            if (!isConnectionCancelled(error)) console.error('Failed to connect:', error);
            throw error;
        }
    }, [rosService]);

    const disconnect = useCallback(() => {
        rosService.disconnect();
    }, [rosService]);

    return {
        connectionStatus,
        isConnected: connectionStatus === 'connected',
        isConnecting: connectionStatus === 'connecting',
        isDisconnected: connectionStatus === 'disconnected',
        currentUrl,
        connect,
        disconnect
    };
}
