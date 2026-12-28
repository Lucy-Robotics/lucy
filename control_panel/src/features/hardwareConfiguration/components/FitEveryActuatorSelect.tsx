/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { CSSProperties } from 'react';
import { Select } from 'antd';
import { type ActuatorModelChoices, modelsForEveryActuator } from '../../../Utils/actuatorModelChoices.ts';

export interface FitEveryActuatorSelectProps {
    choices: ActuatorModelChoices;
    disabled: boolean;
    value?: string | null;
    size?: 'small' | 'middle';
    style?: CSSProperties;
    onFit: (actuatorIds: string[], model: string) => void;
}

export function FitEveryActuatorSelect({ choices, disabled, value = null, size = 'small', style = { minWidth: 190 }, onFit }: FitEveryActuatorSelectProps) {
    const models = modelsForEveryActuator(choices);
    if (models.length === 0) return null;
    return (
        <Select
            size={size}
            aria-label="Servo model of every actuator"
            placeholder="SET ALL MODELS"
            style={style}
            disabled={disabled}
            value={value}
            options={[
                { value: '', label: 'Robot default' },
                ...models.map((model) => ({ value: model, label: model })),
            ]}
            onChange={(model: string | null) => onFit(Object.keys(choices), model ?? '')}
        />
    );
}
