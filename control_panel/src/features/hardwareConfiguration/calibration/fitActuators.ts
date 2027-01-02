/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { modelByActuator, type ActuatorModelChoices } from '../../../Utils/actuatorModelChoices.ts';

export type SendCommand = (command: string, argument?: string) => Promise<boolean>;

export const fitActuatorsWith = (send: SendCommand, choices: ActuatorModelChoices) =>
    (actuatorIds: string[], model: string): void => {
        void send('fit_actuators', JSON.stringify(modelByActuator(choices, actuatorIds, model)));
    };
