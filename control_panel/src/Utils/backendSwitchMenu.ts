/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { createElement } from 'react';
import type { MenuProps } from 'antd';
import { AppstoreAddOutlined } from '@ant-design/icons';
import { robotLabel } from './robotPackages.ts';
import { InstallLabel } from '../Components/ControlPage/InstallLabel.tsx';
import { NewLabel } from '../Components/NewDot.tsx';

export const HARDWARE_BACKEND = 'hardware';
const MANAGE_BACKENDS_KEY = 'manage-backends';

export const backendLabel = (backend: string): string => {
    const name = robotLabel(backend);
    return name.charAt(0).toUpperCase() + name.slice(1);
};

export const notRunningOn = (robotName: string, backend: string): string => `${robotName} does not run on ${backendLabel(backend)}`;

export interface RefusedBackends {
    robotName: string;
    backends: string[];
}

export interface InstallableBackend {
    backend: string;
    size: string;
    onInstall: () => void;
}

export function backendSwitchMenu(active: string, backends: string[], onSelect: (backend: string) => void, onManage?: () => void, refused?: RefusedBackends, newBackends: string[] = [], onSeen?: (backend: string) => void, installable: InstallableBackend[] = []): MenuProps {
    return {
        selectable: true,
        selectedKeys: [active],
        onClick: ({ key }) => {
            if (key === MANAGE_BACKENDS_KEY) onManage?.();
            else if (key !== active) onSelect(key);
        },
        items: [
            ...backends.map((backend) => ({
                key: backend,
                label: newBackends.includes(backend) ? createElement(NewLabel, { onSeen: () => onSeen?.(backend) }, backendLabel(backend)) : backendLabel(backend),
                ...(refused?.backends.includes(backend) ? { disabled: true, title: notRunningOn(refused.robotName, backend) } : {}),
            })),
            ...installable.map((entry) => ({ key: `install-${entry.backend}`, type: 'group' as const, label: createElement(InstallLabel, entry) })),
            ...(onManage ? [
                { key: 'backend-divider', type: 'divider' as const },
                { key: MANAGE_BACKENDS_KEY, label: 'Manage backends…', icon: createElement(AppstoreAddOutlined) },
            ] : []),
        ],
    };
}
