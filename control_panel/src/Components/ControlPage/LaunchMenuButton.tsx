/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useRef, useState } from 'react';
import { Dropdown, Tooltip, type MenuProps } from 'antd';
import { DownOutlined } from '@ant-design/icons';
import { canHover } from '../../Utils/canHover.ts';
import { HUD_TOOLTIP_DELAY_S } from './ControlToggleButton';
import { SwitchRing } from './SwitchRing.tsx';
import { NewDot } from '../NewDot.tsx';

/** A click this soon after hovering opened the menu was meant to open it. */
const OPENING_CLICK_MS = 300;

interface LaunchMenuButtonProps {
    kind: 'Robot' | 'Backend';
    /** Empty while none is chosen. */
    name: string;
    menu: MenuProps;
    /** The robot and its backend load as one: a ring runs around both menus. */
    isLoading?: boolean;
    blockedReason: string | null;
    /** The menu holds a module that was just installed. */
    hasNew?: boolean;
}

export const LaunchMenuButton = ({ kind, name, menu, isLoading = false, blockedReason, hasNew = false }: LaunchMenuButtonProps) => {
    const [isOpen, setIsOpen] = useState(false);
    const openedAt = useRef(0);
    const isBlocked = blockedReason !== null;
    if (isBlocked && isOpen) setIsOpen(false);
    const changeOpen = (open: boolean) => {
        if (open) openedAt.current = performance.now();
        setIsOpen(open);
    };
    const label = name || `Choose a ${kind.toLowerCase()}`;
    return (
        <Tooltip placement="bottomLeft" title={blockedReason} mouseEnterDelay={HUD_TOOLTIP_DELAY_S}>
            {/* A disabled button fires no pointer events, so the wrapper carries the tooltip. */}
            <span className="robot-menu-slot">
                {/* A tap also counts as hovering, which would open the menu again once an entry is picked. */}
                <Dropdown menu={menu} trigger={canHover ? ['hover', 'click'] : ['click']} mouseEnterDelay={0} open={isOpen} onOpenChange={changeOpen} placement="bottomLeft" disabled={isBlocked}>
                    <button
                        type="button"
                        className={`chamfer-box robot-menu-btn${isLoading ? ' is-loading' : ''}${name ? '' : ' is-unset'}`}
                        disabled={isBlocked}
                        aria-label={`${kind}: ${label}${hasNew ? `, new ${kind.toLowerCase()} in the menu` : ''}`}
                        aria-busy={isLoading}
                        aria-haspopup={isBlocked ? undefined : 'menu'}
                        onClick={() => {
                            if (performance.now() - openedAt.current < OPENING_CLICK_MS) setIsOpen(true);
                        }}
                    >
                        {hasNew && <NewDot />}
                        <span className="robot-menu-name">{label}</span>
                        <DownOutlined className="robot-menu-caret" />
                    </button>
                </Dropdown>
                {isLoading && <SwitchRing />}
            </span>
        </Tooltip>
    );
};
