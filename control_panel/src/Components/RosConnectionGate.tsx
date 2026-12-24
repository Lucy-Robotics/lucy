/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ReactNode } from 'react';
import { useRosConnection } from '../hooks/useRosConnection.hook.ts';
import { StackProgress } from './ControlPage/StackProgress.tsx';

/** The control page's connection screen while the ROS bridge is away. The page stays mounted, so unsaved edits survive. */
export function RosConnectionGate({ children }: { children: ReactNode }) {
    const { isConnected, isConnecting } = useRosConnection();

    return (
        <>
            {!isConnected && (
                <StackProgress
                    target={null}
                    robot={null}
                    status={null}
                    isConnected={false}
                    timedOut={false}
                    connectButton={!isConnecting}
                    onDismiss={() => undefined}
                />
            )}
            <div style={{ display: isConnected ? 'contents' : 'none' }}>{children}</div>
        </>
    );
}
