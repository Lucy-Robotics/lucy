/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { useHref, useLocation, useNavigate } from 'react-router-dom';
import { Button, Space, Grid, Tooltip } from 'antd';
import { ControlOutlined, EditOutlined } from '@ant-design/icons';
import { ROUTES } from '../Constants/routes.ts';
import { MODULE_PAGES } from '../features/panelModules.ts';
import { useActiveHardwareRos } from '../contexts/ActiveHardwareRosContext.tsx';
import { useRobotInstancesContext } from '../contexts/RobotInstancesContext.tsx';
import { useIsSwitchHeld } from '../contexts/SwitchHoldContext.tsx';

const { useBreakpoint } = Grid;

const navigationItems = [
    { to: ROUTES.control, label: 'CONTROL', icon: <ControlOutlined /> },
    ...MODULE_PAGES.map(({ path, label, icon }) => ({ to: path, label, icon })),
    { to: ROUTES.robotConfiguration, label: 'CONFIGURATION', icon: <EditOutlined /> },
];

interface NavItemProps {
    to: string;
    label: string;
    icon: React.ReactNode;
    compact: boolean;
}

/** One link styled as a button, so keyboard focus stops once and shows the button's focus ring. */
const NavItem: React.FC<NavItemProps> = ({ to, label, icon, compact }) => {
    const location = useLocation();
    const navigate = useNavigate();
    const href = useHref(to);
    const isActive = location.pathname === to;

    const onClick = (event: React.MouseEvent<HTMLElement>) => {
        // Modified clicks keep the browser's own behaviour (new tab, new window).
        if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        navigate(to);
    };

    return (
        <Tooltip title={compact ? label : undefined}>
            <Button
                href={href}
                onClick={onClick}
                aria-label={label}
                aria-current={isActive ? 'page' : undefined}
                className={`nav-item-btn ${isActive ? 'active' : ''}`}
                icon={icon}
            >
                {!compact && label}
            </Button>
        </Tooltip>
    );
};

export const Navigation: React.FC = () => {
    const screens = useBreakpoint();
    const { described, emulated } = useActiveHardwareRos();
    const { isAnotherLucy } = useRobotInstancesContext();
    // During a switch, the description is still the one of the robot being left.
    const isSwitchHeld = useIsSwitchHeld();
    const hasConfiguration = described && !emulated && !isAnotherLucy && !isSwitchHeld;

    const compact = !screens.xl;
    const pages = navigationItems.filter(({ to }) => hasConfiguration || to !== ROUTES.robotConfiguration);

    if (pages.length < 2) return null;

    return (
        <nav style={{ display: 'flex', justifyContent: screens.md ? 'center' : 'flex-start', gridColumn: 2 }}>
            <Space size={8}>
                {pages.map(item => (
                    <NavItem key={item.to} {...item} compact={compact} />
                ))}
            </Space>
        </nav>
    );
};

export default Navigation;
