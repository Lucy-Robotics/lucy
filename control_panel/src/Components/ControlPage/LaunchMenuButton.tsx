/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import { Dropdown, Tooltip, type MenuProps } from 'antd';
import { DownOutlined } from '@ant-design/icons';
import { canHover } from '../../Utils/canHover.ts';
import { HUD_TOOLTIP_DELAY_S } from './ControlToggleButton';
import { SwitchRing } from './SwitchRing.tsx';

interface LaunchMenuButtonProps {
    kind: 'Robot' | 'Backend';
    /** Empty while none is chosen. */
    name: string;
    menu: MenuProps;
    /** The robot and its backend load as one: a ring runs around both menus, locked but not greyed. */
    isLoading?: boolean;
    blockedReason: string | null;
}

export const LaunchMenuButton = ({ kind, name, menu, isLoading = false, blockedReason }: LaunchMenuButtonProps) => {
    const [isOpen, setIsOpen] = useState(false);
    const isBlocked = blockedReason !== null;
    if (isBlocked && isOpen) setIsOpen(false);
    const label = name || `Choose a ${kind.toLowerCase()}`;
    return (
        <Tooltip placement="bottomLeft" title={blockedReason} mouseEnterDelay={HUD_TOOLTIP_DELAY_S}>
            {/* A disabled button fires no pointer events, so the wrapper carries the tooltip. */}
            <span className="robot-menu-slot">
                {/* A tap also counts as hovering, which would open the menu again once an entry is picked. */}
                <Dropdown menu={menu} trigger={canHover ? ['hover', 'click'] : ['click']} open={isOpen} onOpenChange={setIsOpen} placement="bottomLeft" disabled={isBlocked}>
                    <button
                        type="button"
                        className={`chamfer-box robot-menu-btn${isLoading ? ' is-loading' : ''}${name ? '' : ' is-unset'}`}
                        disabled={isBlocked}
                        aria-label={`${kind}: ${label}`}
                        aria-busy={isLoading}
                        aria-haspopup={isBlocked ? undefined : 'menu'}
                        // Hovering has opened the menu by the time of the click, which would close it.
                        onClick={canHover ? () => setIsOpen(true) : undefined}
                    >
                        <span className="robot-menu-name">{label}</span>
                        <DownOutlined className="robot-menu-caret" />
                    </button>
                </Dropdown>
                {isLoading && <SwitchRing />}
            </span>
        </Tooltip>
    );
};
