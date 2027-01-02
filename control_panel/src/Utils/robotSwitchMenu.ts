/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { createElement } from 'react';
import type { MenuProps } from 'antd';
import { AppstoreAddOutlined } from '@ant-design/icons';
import { robotLabel } from './robotPackages.ts';
import type { RobotList } from './robotPackages.ts';
import { NewLabel } from '../Components/NewDot.tsx';

const MANAGE_ROBOTS_KEY = 'manage-robots';

export function robotSwitchMenu(robots: RobotList, onSelect: (robotPackage: string) => void, onManage?: () => void, newModules: string[] = [], onSeen?: (robotPackage: string) => void): MenuProps {
    const label = (robotPackage: string) => robotLabel(robotPackage, robots.names);
    return {
        selectable: true,
        selectedKeys: [robots.active],
        onClick: ({ key }) => {
            if (key === MANAGE_ROBOTS_KEY) onManage?.();
            else if (key !== robots.active) onSelect(key);
        },
        items: [
            ...robots.available.map((robotPackage) => ({ key: robotPackage, label: newModules.includes(robotPackage) ? createElement(NewLabel, { onSeen: () => onSeen?.(robotPackage) }, label(robotPackage)) : label(robotPackage) })),
            ...(onManage && robots.supported.length > 0 ? [
                { key: 'robot-divider', type: 'divider' as const },
                { key: MANAGE_ROBOTS_KEY, label: 'Manage robots…', icon: createElement(AppstoreAddOutlined) },
            ] : []),
        ],
    };
}
