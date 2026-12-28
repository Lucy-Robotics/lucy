/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Select } from 'antd';
import type { ActuatorModelChoice } from '../../../Utils/actuatorModelChoices.ts';

export interface ActuatorModelSelectProps {
    actuatorId: string;
    model: string;
    choice: ActuatorModelChoice | undefined;
    disabled?: boolean;
    onFit: (actuatorIds: string[], model: string) => void;
}

export function ActuatorModelSelect({ actuatorId, model, choice, disabled = false, onFit }: ActuatorModelSelectProps) {
    if (!choice) return <span>{model || '-'}</span>;
    return (
        <Select
            size="small"
            aria-label={`Servo model of ${actuatorId}`}
            style={{ width: '100%', minWidth: 210 }}
            disabled={disabled}
            value={model}
            options={choice.options.map((option) => ({
                value: option,
                label: option === choice.default ? `${option} (robot default)` : option,
            }))}
            onChange={(next) => onFit([actuatorId], next === choice.default ? '' : next)}
        />
    );
}
