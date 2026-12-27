/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ReactNode } from 'react';
import type { RobotList } from '../../Utils/robotPackages.ts';
import { RobotMenuButton } from './RobotMenuButton.tsx';
import { BackendMenuButton } from './BackendMenuButton.tsx';

interface LaunchToolbarProps {
    robotSwitchBlocked: string | null;
    alerts?: ReactNode;
    /** The names are on their way: a menu without one keeps its place. */
    isWaiting?: boolean;
    legacy: {
        robotPackage: string | undefined;
        robots: RobotList | null;
        switchingTo: string | null;
        select: (robotPackage: string) => void;
        manage: () => void;
    } | null;
    backend?: {
        active: string;
        available: string[];
        switchingTo: string | null;
        select: (backend: string) => void;
        manage: () => void;
    } | null;
    children?: ReactNode;
}

export function LaunchToolbar({ robotSwitchBlocked, alerts, isWaiting, legacy, backend, children }: LaunchToolbarProps) {
    const menuPlaceholder = isWaiting ? <span className="chamfer-box robot-menu-btn menu-placeholder" aria-hidden /> : null;
    return (
        <div className="viewer-toolbar">
            <div className="viewer-toolbar-menus">
                {legacy?.robotPackage ? (
                    <RobotMenuButton
                        robotPackage={legacy.robotPackage}
                        robots={legacy.robots}
                        switchingTo={legacy.switchingTo}
                        blockedReason={robotSwitchBlocked}
                        onSelect={legacy.select}
                        onManage={legacy.manage}
                    />
                ) : menuPlaceholder}
                {backend ? (
                    <BackendMenuButton
                        backend={backend.active}
                        backends={backend.available}
                        switchingTo={backend.switchingTo}
                        blockedReason={robotSwitchBlocked}
                        onSelect={backend.select}
                        onManage={backend.manage}
                    />
                ) : menuPlaceholder}
            </div>
            <div className="viewer-toolbar-alerts">{alerts}</div>
            <div className="viewer-toolbar-end">{children}</div>
        </div>
    );
}
