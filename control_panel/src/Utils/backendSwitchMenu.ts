/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { createElement } from 'react';
import type { MenuProps } from 'antd';
import { AppstoreAddOutlined } from '@ant-design/icons';

export const HARDWARE_BACKEND = 'hardware';
const MANAGE_BACKENDS_KEY = 'manage-backends';

export const backendLabel = (backend: string): string => backend.charAt(0).toUpperCase() + backend.slice(1);

export function backendSwitchMenu(active: string, backends: string[], onSelect: (backend: string) => void, onManage?: () => void): MenuProps {
    return {
        selectable: true,
        selectedKeys: [active],
        onClick: ({ key }) => {
            if (key === MANAGE_BACKENDS_KEY) onManage?.();
            else if (key !== active) onSelect(key);
        },
        items: [
            ...backends.map((backend) => ({ key: backend, label: backendLabel(backend) })),
            ...(onManage ? [
                { key: 'backend-divider', type: 'divider' as const },
                { key: MANAGE_BACKENDS_KEY, label: 'Manage backends…', icon: createElement(AppstoreAddOutlined) },
            ] : []),
        ],
    };
}
