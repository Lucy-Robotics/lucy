/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import { useTopic } from '@panel/hooks/useTopic.ts';
import { numberParam, steeringAngle, stringParam } from './wheelDriveReadout.ts';

const READOUT_THROTTLE_MS = 100;

interface VescState {
    state: { voltage_input: number; speed: number };
}

/** Speed and battery from the VESC telemetry, steering from the last servo command. */
export function useWheelReadouts(params: Record<string, unknown>) {
    const [core, setCore] = useState<VescState['state'] | null>(null);
    const [servo, setServo] = useState<number | null>(null);

    // /odom is not usable here: vesc_to_odom stays silent until the first servo command.
    useTopic<VescState>(
        stringParam(params, 'state_topic', '/sensors/core'), 'vesc_msgs/msg/VescStateStamped', true,
        (msg) => setCore(msg.state), false, READOUT_THROTTLE_MS,
    );
    useTopic<{ data: number }>(
        stringParam(params, 'steering_topic', '/sensors/servo_position_command'), 'std_msgs/msg/Float64', true,
        (msg) => setServo(msg.data), false, READOUT_THROTTLE_MS,
    );

    const gain = numberParam(params, 'speed_to_erpm_gain', 4614);
    const offset = numberParam(params, 'speed_to_erpm_offset', 0);
    return {
        speed: core === null ? null : (core.speed - offset) / gain,
        volts: core?.voltage_input ?? null,
        angle: servo === null
            ? null
            : steeringAngle(servo, numberParam(params, 'servo_gain', -0.88), numberParam(params, 'servo_offset', 0.5)),
    };
}
