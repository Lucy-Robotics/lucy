/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ReactNode } from 'react';
import { Tooltip } from 'antd';
import { AppstoreOutlined } from '@ant-design/icons';
import type { RobotList } from '../../Utils/robotPackages.ts';
import { RobotMenuButton } from './RobotMenuButton.tsx';
import { BackendMenuButton } from './BackendMenuButton.tsx';
import { HUD_TOOLTIP_DELAY_S } from './ControlToggleButton';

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
    backend?: {
        active: string;
        available: string[];
        switchingTo: string | null;
        select: (backend: string) => void;
        manage: () => void;
    } | null;
    manageAddons?: () => void;
    children?: ReactNode;
}

export function LaunchToolbar({ robotSwitchBlocked, alerts, legacy, backend, manageAddons, children }: LaunchToolbarProps) {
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
            {backend ? (
                <BackendMenuButton
                    backend={backend.active}
                    backends={backend.available}
                    switchingTo={backend.switchingTo}
                    blockedReason={robotSwitchBlocked}
                    onSelect={backend.select}
                    onManage={backend.manage}
                />
            ) : null}
            {manageAddons ? (
                <Tooltip placement="bottomLeft" title="Manage addons" mouseEnterDelay={HUD_TOOLTIP_DELAY_S}>
                    <button type="button" className="chamfer-box robot-menu-btn" onClick={manageAddons}>
                        <AppstoreOutlined className="robot-menu-icon" />
                        Addons
                    </button>
                </Tooltip>
            ) : null}
            <div className="viewer-toolbar-alerts">{alerts}</div>
            <div className="viewer-toolbar-end">{children}</div>
        </div>
    );
}
