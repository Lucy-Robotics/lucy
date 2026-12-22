/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { createElement } from 'react';
import type { MenuProps } from 'antd';
import { AppstoreAddOutlined } from '@ant-design/icons';
import { robotLabel } from './robotPackages.ts';
import type { RobotList } from './robotPackages.ts';

const MANAGE_ROBOTS_KEY = 'manage-robots';

export function robotSwitchMenu(robots: RobotList, onSelect: (robotPackage: string) => void, onManage: () => void): MenuProps {
    return {
        selectable: true,
        selectedKeys: [robots.active],
        onClick: ({ key }) => {
            if (key === MANAGE_ROBOTS_KEY) onManage();
            else if (key !== robots.active) onSelect(key);
        },
        items: [
            { key: 'robot-title', type: 'group', label: 'SWITCH ROBOT (RESTARTS LUCY)' },
            ...robots.available.map((robotPackage) => ({ key: robotPackage, label: robotLabel(robotPackage) })),
            { key: 'robot-divider', type: 'divider' },
            { key: MANAGE_ROBOTS_KEY, label: 'Manage robots…', icon: createElement(AppstoreAddOutlined) },
        ],
    };
}
