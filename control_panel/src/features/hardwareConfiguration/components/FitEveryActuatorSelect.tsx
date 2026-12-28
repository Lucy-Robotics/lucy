/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Select } from 'antd';
import { type ActuatorModelChoices, modelsForEveryActuator } from '../../../Utils/actuatorModelChoices.ts';

export interface FitEveryActuatorSelectProps {
    choices: ActuatorModelChoices;
    disabled: boolean;
    onFit: (actuatorIds: string[], model: string) => void;
}

export function FitEveryActuatorSelect({ choices, disabled, onFit }: FitEveryActuatorSelectProps) {
    const models = modelsForEveryActuator(choices);
    if (models.length === 0) return null;
    return (
        <Select
            size="small"
            aria-label="Servo model of every actuator"
            placeholder="SET ALL MODELS"
            style={{ minWidth: 190 }}
            disabled={disabled}
            value={null}
            options={[
                { value: '', label: 'Robot default' },
                ...models.map((model) => ({ value: model, label: model })),
            ]}
            onChange={(model: string | null) => onFit(Object.keys(choices), model ?? '')}
        />
    );
}
