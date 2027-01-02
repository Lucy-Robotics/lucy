/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Typography } from 'antd';
import { FitEveryActuatorSelect } from '../components/FitEveryActuatorSelect.tsx';
import type { CalibrationStatus } from './calibrationModel.ts';
import { fitActuatorsWith, type SendCommand } from './fitActuators.ts';

const { Text } = Typography;

export interface ServoModelRowProps {
    status: Pick<CalibrationStatus, 'joints' | 'model_choices'>;
    busy: boolean;
    send: SendCommand;
}

export function ServoModelRow({ status, busy, send }: ServoModelRowProps) {
    const choices = status.model_choices;
    if (Object.keys(choices).length === 0) return null;
    const models = new Set(status.joints.map((joint) => joint.model));
    const [shared] = models;
    return (
        <div data-testid="servo-model" style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8, margin: '12px 0' }}>
            <Text style={{ flex: 'none' }}>Servo model</Text>
            <FitEveryActuatorSelect
                choices={choices}
                disabled={busy}
                value={models.size === 1 ? shared : null}
                size="middle"
                style={{ flex: '1 1 140px', minWidth: 0 }}
                onFit={fitActuatorsWith(send, choices)}
            />
        </div>
    );
}
