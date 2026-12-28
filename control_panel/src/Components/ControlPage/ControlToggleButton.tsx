/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Tooltip } from 'antd';
import { LoadingOutlined } from '@ant-design/icons';
import { JoystickOutlined } from './JoystickIcon';

export const HUD_TOOLTIP_DELAY_S = 0.3;

interface ControlToggleButtonProps {
    isOn: boolean;
    isLoading?: boolean;
    unavailable?: boolean;
    /** Locked for the time of a switch, but drawn as before. */
    isPaused?: boolean;
    onToggle: () => void;
    hint: string;
}

export const ControlToggleButton = ({ isOn, isLoading = false, unavailable = false, isPaused = false, onToggle, hint }: ControlToggleButtonProps) => (
    <Tooltip placement="bottomRight" title={hint} mouseEnterDelay={HUD_TOOLTIP_DELAY_S}>
        <span className="control-toggle-anchor">
        <button
            type="button"
            className={`chamfer-box control-toggle${isOn ? ' is-on' : ''}${unavailable ? ' is-unavailable' : ''}`}
            aria-label="Control Robot"
            aria-pressed={isOn}
            aria-busy={isLoading}
            disabled={isLoading || unavailable || isPaused}
            onClick={onToggle}
        >
            {isLoading
                ? <LoadingOutlined className="control-toggle-icon" />
                : <JoystickOutlined className="control-toggle-icon" />}
            <span className="control-toggle-label">
                <span className={isOn ? undefined : 'is-current'}>TAKE CONTROL</span>
                <span className={isOn ? 'is-current' : undefined}>RELEASE CONTROL</span>
            </span>
        </button>
        </span>
    </Tooltip>
);

export default ControlToggleButton;
