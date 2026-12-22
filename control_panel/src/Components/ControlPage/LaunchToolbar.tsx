/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ReactNode } from 'react';
import type { RobotList } from '../../Utils/robotPackages.ts';
import { RobotMenuButton } from './RobotMenuButton.tsx';

interface LaunchToolbarProps {
    robotSwitchBlocked: string | null;
    alerts?: ReactNode;
    legacy: {
        robotPackage: string | undefined;
        robots: RobotList | null;
        switchingTo: string | null;
        select: (robotPackage: string) => void;
        manage: () => void;
    } | null;
    children?: ReactNode;
}

export function LaunchToolbar({ robotSwitchBlocked, alerts, legacy, children }: LaunchToolbarProps) {
    return (
        <div className="viewer-toolbar">
            {legacy?.robotPackage ? (
                <RobotMenuButton
                    robotPackage={legacy.robotPackage}
                    robots={legacy.robots}
                    switchingTo={legacy.switchingTo}
                    blockedReason={robotSwitchBlocked}
                    onSelect={legacy.select}
                    onManage={legacy.manage}
                />
            ) : null}
            <div className="viewer-toolbar-alerts">{alerts}</div>
            <div className="viewer-toolbar-end">{children}</div>
        </div>
    );
}
