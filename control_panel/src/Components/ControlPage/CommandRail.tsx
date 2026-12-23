/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import { Dropdown, Tooltip } from 'antd';
import type { MenuProps } from 'antd';
import { EllipsisOutlined } from '@ant-design/icons';
import { splitRailOverflow } from './railOverflow.ts';

export const COMMAND_RAIL_WIDTH = 74;

export interface RailItem {
    key: string;
    icon: ReactNode;
    label: string;
    caption?: string;
    detail?: string;
    onClick?: () => void;
    active?: boolean;
    disabled?: boolean;
    disabledReason?: string;
    danger?: boolean;
    menu?: MenuProps;
}

export interface RailGroup {
    key: string;
    label: string;
    items: RailItem[];
    pinEnd?: boolean;
}

const canHover = typeof window !== 'undefined' && window.matchMedia?.('(hover: hover)').matches !== false;

const HORIZONTAL_SLOT_PX = 56;

function useViewportWidth(): number {
    const [width, setWidth] = useState(() => window.innerWidth);
    useEffect(() => {
        const onResize = () => setWidth(window.innerWidth);
        window.addEventListener('resize', onResize);
        return () => window.removeEventListener('resize', onResize);
    }, []);
    return width;
}

function overflowItem(hidden: RailItem[]): RailItem {
    const menuItems: MenuProps['items'] = hidden.map((item) => ({
        key: item.key,
        icon: item.icon,
        label: item.active ? `${item.label} (on)` : item.label,
        disabled: item.disabled,
        children: item.menu?.items,
    }));
    return {
        key: 'rail-more',
        icon: <EllipsisOutlined />,
        label: 'More',
        caption: 'MORE',
        menu: {
            items: menuItems,
            onClick: (info) => {
                const owner = hidden.find((item) => info.keyPath.includes(item.key));
                if (!owner) return;
                if (owner.menu) owner.menu.onClick?.(info);
                else owner.onClick?.();
            },
        },
    };
}

interface CommandRailProps {
    groups: RailGroup[];
    orientation: 'vertical' | 'horizontal';
    className?: string;
    style?: React.CSSProperties;
}

export const CommandRail = React.forwardRef<HTMLDivElement, CommandRailProps>(
    ({ groups, orientation, className = '', style }, ref) => {
        const placement = orientation === 'vertical' ? 'right' : 'top';
        const viewportWidth = useViewportWidth();
        const capacity = Math.floor(viewportWidth / HORIZONTAL_SLOT_PX) - (groups.length - 1);
        const { shown, hidden } = orientation === 'horizontal'
            ? splitRailOverflow<RailItem, RailGroup>(groups, capacity)
            : { shown: groups, hidden: [] };
        const shownGroups = hidden.length > 0
            ? [...shown, { key: 'rail-more', label: 'More', items: [overflowItem(hidden)] }]
            : shown;

        const renderItem = (item: RailItem) => {
            const button = (
                <button
                    type="button"
                    className={`rail-btn${item.danger ? ' rail-btn-danger' : ''}`}
                    aria-label={item.label}
                    aria-pressed={item.active}
                    aria-haspopup={item.menu ? 'menu' : undefined}
                    disabled={item.disabled}
                    onClick={item.menu ? undefined : item.onClick}
                >
                    <span className="rail-icon">{item.icon}</span>
                    {item.caption && <span className="rail-caption">{item.caption}</span>}
                    {item.detail && <span className="rail-detail">{item.detail}</span>}
                </button>
            );

            return (
                <Tooltip
                    key={item.key}
                    placement={placement}
                    title={item.disabled ? (item.disabledReason ?? item.label) : (canHover ? item.label : undefined)}
                >
                    <span className="rail-slot">
                        {item.menu && !item.disabled ? (
                            <Dropdown menu={item.menu} trigger={['click']} placement="topLeft">
                                {button}
                            </Dropdown>
                        ) : button}
                    </span>
                </Tooltip>
            );
        };

        return (
            <div
                ref={ref}
                role="toolbar"
                aria-label="Robot controls"
                aria-orientation={orientation}
                data-orientation={orientation}
                className={`command-rail ${className}`.trim()}
                style={style}
            >
                {shownGroups.map((group, index) => (
                    <React.Fragment key={group.key}>
                        {index > 0 && (
                            <span className={`rail-divider${group.pinEnd ? ' rail-divider-end' : ''}`} aria-hidden />
                        )}
                        <div className="rail-group" role="group" aria-label={group.label}>
                            {group.items.map(renderItem)}
                        </div>
                    </React.Fragment>
                ))}
            </div>
        );
    },
);

CommandRail.displayName = 'CommandRail';

export default CommandRail;
