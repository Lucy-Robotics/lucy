/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { lazy } from 'react';
import { ControlOutlined } from '@ant-design/icons';
import type { PanelModule } from '@panel/features/panelModules.ts';
import { WheelDrive } from './WheelDrive.tsx';

export default {
    components: { wheel_drive: WheelDrive },
    page: {
        path: '/gamepad',
        label: 'GAMEPAD',
        icon: <ControlOutlined />,
        component: lazy(() => import('./GamepadPage.tsx')),
        removeScrollbars: false,
        loadingLabel: 'LOADING GAMEPAD',
        loadingDetail: 'Preparing the gamepad settings.',
    },
} satisfies PanelModule;
