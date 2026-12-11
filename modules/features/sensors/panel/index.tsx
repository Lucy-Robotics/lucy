/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { lazy } from 'react';
import { FundProjectionScreenOutlined } from '@ant-design/icons';
import type { PanelFeature } from '@panel/features/panelFeatures.ts';

export default {
    page: {
        path: '/sensors',
        label: 'SENSORS',
        icon: <FundProjectionScreenOutlined />,
        component: lazy(() => import('./SensorDisplay.tsx')),
        removeScrollbars: false,
        loadingLabel: 'LOADING SENSORS',
        loadingDetail: 'Preparing the sensor display.',
    },
} satisfies PanelFeature;
