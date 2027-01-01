/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import { Dropdown, Popover, Tooltip } from 'antd';
import type { MenuProps } from 'antd';
import { EllipsisOutlined } from '@ant-design/icons';
import { canHover } from '../../Utils/canHover.ts';
import { splitRailOverflow } from './railOverflow.ts';
import { NewDot } from '../NewDot.tsx';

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
    /** Just installed, and not looked at yet. */
    isNew?: boolean;
    onSeen?: () => void;
}

const itemName = ({ label, isNew }: RailItem) => (isNew ? `${label}, new` : label);

export interface RailGroup {
    key: string;
    label: string;
    items: RailItem[];
    pinEnd?: boolean;
}

/** What the horizontal rail takes in index.css: a button with its gap, a divider, both ends. */
const HORIZONTAL_SLOT_PX = 54;
const HORIZONTAL_DIVIDER_PX = 5;
const HORIZONTAL_ENDS_PX = 8;
/** Four 60 px buttons and their gaps: the popover opens leftwards from MORE and must fit on a phone. */
const MORE_WIDTH_PX = 252;

function useViewportWidth(): number {
    const [width, setWidth] = useState(() => window.innerWidth);
    useEffect(() => {
        const onResize = () => setWidth(window.innerWidth);
        window.addEventListener('resize', onResize);
        return () => window.removeEventListener('resize', onResize);
    }, []);
    return width;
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
        const capacity = Math.floor((viewportWidth - HORIZONTAL_ENDS_PX - groups.length * HORIZONTAL_DIVIDER_PX) / HORIZONTAL_SLOT_PX);
        const { shown, hidden } = orientation === 'horizontal'
            ? splitRailOverflow<RailItem, RailGroup>(groups, capacity)
            : { shown: groups, hidden: [] };
        const [moreOpen, setMoreOpen] = useState(false);
        const isMoreNew = hidden.some(({ isNew }) => isNew);

        const renderButton = (item: RailItem) => (
            <button
                type="button"
                className={`rail-btn${item.danger ? ' rail-btn-danger' : ''}`}
                aria-label={itemName(item)}
                aria-pressed={item.active}
                aria-haspopup={item.menu ? 'menu' : undefined}
                disabled={item.disabled}
                onClick={item.menu ? undefined : item.onClick}
            >
                <span className="rail-icon" aria-hidden>{item.icon}</span>
                {item.caption && <span className="rail-caption">{item.caption}</span>}
                {item.detail && <span className="rail-detail">{item.detail}</span>}
            </button>
        );

        const renderItem = (item: RailItem) => {
            const button = renderButton(item);
            return (
                <Tooltip
                    key={item.key}
                    placement={placement}
                    title={item.disabled ? (item.disabledReason ?? item.label) : (canHover ? itemName(item) : undefined)}
                    onOpenChange={(isOpen) => { if (isOpen) item.onSeen?.(); }}
                >
                    <span className="rail-slot">
                        {item.menu && !item.disabled ? (
                            <Dropdown menu={item.menu} trigger={['click']} placement="topLeft">
                                {button}
                            </Dropdown>
                        ) : button}
                        {item.isNew && <NewDot />}
                    </span>
                </Tooltip>
            );
        };

        const renderGroup = (group: RailGroup) => (
            <React.Fragment key={group.key}>
                {group !== shown[0] && (
                    <span className={`rail-divider${group.pinEnd ? ' rail-divider-end' : ''}`} aria-hidden />
                )}
                <div className={`rail-group${group.pinEnd ? ' rail-group-end' : ''}`} role="group" aria-label={group.label}>
                    {group.items.map(renderItem)}
                </div>
            </React.Fragment>
        );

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
                {shown.filter((group) => !group.pinEnd).map(renderGroup)}
                {hidden.length > 0 && (
                    <>
                        <span className="rail-divider" aria-hidden />
                        <Popover
                            trigger="click"
                            placement="topRight"
                            align={{ overflow: { shiftX: true } }}
                            open={moreOpen}
                            onOpenChange={setMoreOpen}
                            content={(
                                <div role="group" aria-label="More" style={{ display: 'flex', flexWrap: 'wrap', gap: 4, maxWidth: MORE_WIDTH_PX }}>
                                    {hidden.map((item) => renderItem({
                                        ...item,
                                        caption: item.caption ?? item.label,
                                        onClick: () => { setMoreOpen(false); item.onClick?.(); },
                                    }))}
                                </div>
                            )}
                        >
                            <span className="rail-slot">
                                {renderButton({ key: 'rail-more', icon: <EllipsisOutlined />, label: 'More', caption: 'MORE', active: moreOpen, isNew: isMoreNew })}
                                {isMoreNew && <NewDot />}
                            </span>
                        </Popover>
                    </>
                )}
                {shown.filter((group) => group.pinEnd).map(renderGroup)}
            </div>
        );
    },
);

CommandRail.displayName = 'CommandRail';

export default CommandRail;
