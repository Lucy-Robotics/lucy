/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState, type ReactNode } from 'react';
import type { RobotList } from '../../Utils/robotPackages.ts';
import { RobotMenuButton } from './RobotMenuButton.tsx';
import type { BackendTags } from '../../Utils/backendGroups.ts';
import type { RefusedBackends } from '../../Utils/backendSwitchMenu.ts';
import { BackendMenuButton } from './BackendMenuButton.tsx';

/** Long enough to see the menus start loading in the middle: they are the ones the toolbar shows next. */
const LEAVE_CENTER_MS = 400;

interface LaunchToolbarProps {
    robotSwitchBlocked: string | null;
    alerts?: ReactNode;
    /** The names are on their way: a menu without one keeps its place. */
    isWaiting?: boolean;
    isLoading?: boolean;
    /** No robot runs: the menus stand large in the middle of the empty view, asking for one. */
    isCentered?: boolean;
    legacy: {
        robotPackage: string;
        robots: RobotList | null;
        switchingTo: string | null;
        select: (robotPackage: string) => void;
        manage: () => void;
        newModules?: string[];
        onSeen?: (id: string) => void;
    } | null;
    backend?: {
        active: string;
        available: string[];
        tags?: BackendTags;
        switchingTo: string | null;
        select: (backend: string) => void;
        manage?: () => void;
        refused?: RefusedBackends;
        newModules?: string[];
        onSeen?: (id: string) => void;
    } | null;
    children?: ReactNode;
}

export function LaunchToolbar({ robotSwitchBlocked, alerts, isWaiting, isLoading, isCentered = false, legacy, backend, children }: LaunchToolbarProps) {
    const menuPlaceholder = isWaiting ? <span className="chamfer-box robot-menu-btn menu-placeholder" aria-hidden /> : null;
    const [wasCentered, setWasCentered] = useState(isCentered);
    useEffect(() => {
        const timer = setTimeout(() => setWasCentered(isCentered), isCentered ? 0 : LEAVE_CENTER_MS);
        return () => clearTimeout(timer);
    }, [isCentered]);
    return (
        <div className="viewer-toolbar">
            <div className={`viewer-toolbar-menus${isCentered || wasCentered ? ' is-centered' : ''}`}>
                {legacy ? (
                    <RobotMenuButton
                        robotPackage={legacy.robotPackage}
                        robots={legacy.robots}
                        switchingTo={legacy.switchingTo}
                        isLoading={isLoading}
                        blockedReason={robotSwitchBlocked}
                        onSelect={legacy.select}
                        onManage={legacy.manage}
                        newModules={legacy.newModules}
                        onSeen={legacy.onSeen}
                    />
                ) : menuPlaceholder}
                {backend ? (
                    <BackendMenuButton
                        backend={backend.active}
                        backends={backend.available}
                        tags={backend.tags}
                        switchingTo={backend.switchingTo}
                        isLoading={isLoading}
                        blockedReason={robotSwitchBlocked}
                        onSelect={backend.select}
                        onManage={backend.manage}
                        refused={backend.refused}
                        newBackends={backend.newModules}
                        onSeen={backend.onSeen}
                    />
                ) : menuPlaceholder}
            </div>
            <div className="viewer-toolbar-alerts">{alerts}</div>
            <div className="viewer-toolbar-end">{children}</div>
        </div>
    );
}
