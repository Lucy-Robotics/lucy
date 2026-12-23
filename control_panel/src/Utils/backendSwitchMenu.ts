/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { MenuProps } from 'antd';

export const HARDWARE_BACKEND = 'hardware';

export const backendLabel = (backend: string): string => backend.charAt(0).toUpperCase() + backend.slice(1);

export function backendSwitchMenu(active: string, backends: string[], onSelect: (backend: string) => void): MenuProps {
    return {
        selectable: true,
        selectedKeys: [active],
        onClick: ({ key }) => {
            if (key !== active) onSelect(key);
        },
        items: [
            ...backends.map((backend) => ({ key: backend, label: backendLabel(backend) })),
        ],
    };
}
