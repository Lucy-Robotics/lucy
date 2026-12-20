/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import { useRosConnection } from '../../../hooks/useRosConnection.hook.ts';
import { HardwareConfigHandler } from '../../../Services/ros/handlers/HardwareConfig.handler.ts';
import { sameDetected, type DetectedBoard } from './detectedBoards.ts';

const POLL_MS = 3000;

export function useDetectedBoards(): { boards: DetectedBoard[]; error: string } {
    const { isConnected } = useRosConnection();
    const [boards, setBoards] = useState<DetectedBoard[]>([]);
    const [error, setError] = useState('');

    useEffect(() => {
        if (!isConnected) return;
        let cancelled = false;
        const poll = () =>
            HardwareConfigHandler.listBoards().then(
                (found) => {
                    if (cancelled) return;
                    setBoards((previous) => (sameDetected(previous, found) ? previous : found));
                    setError('');
                },
                (failure: Error) => {
                    if (!cancelled) setError(failure.message);
                },
            );
        poll();
        const timer = window.setInterval(poll, POLL_MS);
        return () => {
            cancelled = true;
            window.clearInterval(timer);
        };
    }, [isConnected]);

    return { boards, error };
}
