/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import ROSLIB from 'roslib';
import { RosBridgeService } from '@panel/Services/ros/ros.service.ts';

export const STATUS_TOPIC = '/lucy/teleop_gamepad/status';
const ENABLE_SERVICE = '/lucy/teleop_gamepad/enable';
const SET_PARAMETERS_SERVICE = '/lucy_teleop_gamepad/set_parameters';
const PARAMETER_DOUBLE = 3;

export interface GamepadStatus {
    enabled: boolean;
    max_speed: number;
    speed_scale: number;
    deadman: boolean;
}

function call(name: string, serviceType: string, request: Record<string, unknown>) {
    const ros = RosBridgeService.getInstance().rosConnection;
    if (!ros) return;
    new ROSLIB.Service({ ros, name, serviceType })
        .callService(new ROSLIB.ServiceRequest(request), () => {}, () => {});
}

export function setGamepadEnabled(enabled: boolean) {
    call(ENABLE_SERVICE, 'std_srvs/srv/SetBool', { data: enabled });
}

export function setSpeedScale(scale: number) {
    call(SET_PARAMETERS_SERVICE, 'rcl_interfaces/srv/SetParameters', {
        parameters: [{ name: 'speed_scale', value: { type: PARAMETER_DOUBLE, double_value: scale } }],
    });
}
