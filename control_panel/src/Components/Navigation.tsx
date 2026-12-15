/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Button, Space, Grid, Tooltip } from 'antd';
import { ClusterOutlined, ControlOutlined, EditOutlined } from '@ant-design/icons';
import { ROUTES } from '../Constants/routes.ts';
import { MODULE_PAGES } from '../features/panelModules.ts';

const { useBreakpoint } = Grid;

const navigationItems = [
    { to: ROUTES.control, label: 'CONTROL', icon: <ControlOutlined /> },
    { to: ROUTES.units, label: 'UNITS', icon: <ClusterOutlined /> },
    ...MODULE_PAGES.map(({ path, label, icon }) => ({ to: path, label, icon })),
    { to: ROUTES.robotConfiguration, label: 'CONFIGURATION', icon: <EditOutlined /> },
];

export const Navigation: React.FC = () => {
    const location = useLocation();
    const screens = useBreakpoint();

    const compact = !screens.xl;

    return (
        <nav style={{ display: 'flex', justifyContent: screens.md ? 'center' : 'flex-start', gridColumn: 2 }}>
            <Space size={8}>
                {navigationItems.map(item => {
                    const isActive = location.pathname === item.to;
                    return (
                        <Tooltip title={compact ? item.label : undefined} key={item.to}>
                            <Link to={item.to} aria-label={item.label}>
                                <Button
                                    className={`nav-item-btn ${isActive ? 'active' : ''}`}
                                    icon={item.icon}
                                >
                                    {!compact && item.label}
                                </Button>
                            </Link>
                        </Tooltip>
                    );
                })}
            </Space>
        </nav>
    );
};

export default Navigation;
