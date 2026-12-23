/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Dropdown, Tooltip } from 'antd';
import { CloudServerOutlined, DownOutlined, LoadingOutlined } from '@ant-design/icons';
import { HUD_TOOLTIP_DELAY_S } from './ControlToggleButton';
import { backendLabel, backendSwitchMenu } from '../../Utils/backendSwitchMenu.ts';

interface BackendMenuButtonProps {
    backend: string;
    backends: string[];
    switchingTo: string | null;
    blockedReason: string | null;
    onSelect: (backend: string) => void;
}

export const BackendMenuButton = ({ backend, backends, switchingTo, blockedReason, onSelect }: BackendMenuButtonProps) => {
    const name = backendLabel(switchingTo ?? backend);
    const reason = blockedReason ?? (backends.length > 1 ? null : 'No other backend is installed');
    const button = (
        <button
            type="button"
            className="chamfer-box robot-menu-btn"
            disabled={reason !== null}
            aria-label={`Backend: ${name}`}
            aria-haspopup={reason === null ? 'menu' : undefined}
        >
            {switchingTo ? <LoadingOutlined className="robot-menu-icon" /> : <CloudServerOutlined className="robot-menu-icon" />}
            {name}
            <DownOutlined className="robot-menu-caret" />
        </button>
    );
    return (
        <Tooltip placement="bottomLeft" title={reason ?? 'Switch backend (restarts Lucy)'} mouseEnterDelay={HUD_TOOLTIP_DELAY_S}>
            <span className="robot-menu-slot">
                {reason === null ? (
                    <Dropdown menu={backendSwitchMenu(backend, backends, onSelect)} trigger={['click']} placement="bottomLeft">
                        {button}
                    </Dropdown>
                ) : button}
            </span>
        </Tooltip>
    );
};
