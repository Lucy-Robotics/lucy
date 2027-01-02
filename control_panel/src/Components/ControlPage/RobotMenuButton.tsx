/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { robotLabel } from '../../Utils/robotPackages';
import type { RobotList } from '../../Utils/robotPackages';
import { LaunchMenuButton } from './LaunchMenuButton.tsx';
import { robotSwitchMenu } from '../../Utils/robotSwitchMenu.ts';

interface RobotMenuButtonProps {
    /** Empty while no robot is chosen. */
    robotPackage: string;
    robots: RobotList | null;
    switchingTo: string | null;
    isLoading?: boolean;
    blockedReason: string | null;
    onSelect: (robotPackage: string) => void;
    onManage?: () => void;
    newModules?: string[];
    onSeen?: (robotPackage: string) => void;
}

export const RobotMenuButton = ({ robotPackage, robots, switchingTo, isLoading, blockedReason, onSelect, onManage, newModules = [], onSeen }: RobotMenuButtonProps) => (
    <LaunchMenuButton
        kind="Robot"
        name={robotLabel(switchingTo ?? robotPackage, robots?.names)}
        menu={robots ? robotSwitchMenu({ ...robots, active: switchingTo ?? robots.active }, onSelect, onManage, newModules, onSeen) : {}}
        hasNew={robots?.available.some((id) => newModules.includes(id))}
        isLoading={isLoading}
        blockedReason={blockedReason ?? (robots ? null : 'Waiting for the robot list')}
    />
);

export default RobotMenuButton;
