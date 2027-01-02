/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { callRosService } from '@panel/Services/ros/callRosService.ts';
import { RosService } from '@panel/Services/ros/ros.service.ts';
import type { ActionInfo, Controls } from './bindings.ts';
import type { DriveControls } from './panelJoy.ts';

export const STATUS_TOPIC = '/lucy/teleop_gamepad/status';
export const JOY_TOPIC = '/joy';
const SET_PARAMETERS_SERVICE = '/lucy_teleop_gamepad/set_parameters';
export const SET_PARAMETERS_ATOMICALLY_SERVICE = '/lucy_teleop_gamepad/set_parameters_atomically';
const PARAMETER_DOUBLE = 3;
const PARAMETER_STRING = 4;

export interface GamepadStatus {
    actions: ActionInfo[];
    controller: string;
    controls: Controls;
    speed_scale: number;
    lowest_mm?: number | null;
    source?: 'car' | 'panel' | null;
}

export interface DriveStatus extends GamepadStatus {
    controls: DriveControls;
    enabled: boolean;
    max_speed: number;
    max_reverse: number;
    boost_speed: number;
    max_steering: number;
    deadman: boolean;
    boosting: boolean;
}

export const isDriveStatus = (status: GamepadStatus | null): status is DriveStatus => !!status && 'enabled' in status;

export const robotIsHere = () => /^wss?:\/\/(localhost|127\.0\.0\.1|\[::1\])[:/]/.test(RosService.getInstance().currentUrl);

export function setSpeedScale(scale: number, onError: () => void) {
    callRosService<{ results: { successful: boolean }[] }>(SET_PARAMETERS_SERVICE, 'rcl_interfaces/srv/SetParameters', {
        parameters: [{ name: 'speed_scale', value: { type: PARAMETER_DOUBLE, double_value: scale } }],
    }).then((response) => response.results.every((r) => r.successful) || onError(), onError);
}

const stringParameter = (name: string, value: string) =>
    ({ name, value: { type: PARAMETER_STRING, string_value: value } });

/** Empty `controls` asks the node for the controller's defaults. Resolves to the rejection reason, if any. */
export async function setControls(controller: string, controls: Controls | null): Promise<string | null> {
    if (!RosService.getInstance().rosConnection) return 'Not connected to the robot.';
    return callRosService<{ result: { successful: boolean; reason: string } }>(
        SET_PARAMETERS_ATOMICALLY_SERVICE,
        'rcl_interfaces/srv/SetParametersAtomically',
        {
            parameters: [
                stringParameter('controller', controller),
                stringParameter('controls', controls ? JSON.stringify(controls) : ''),
            ],
        },
    ).then(
        ({ result }) => (result.successful ? null : result.reason || 'Rejected by the gamepad node.'),
        (error: Error) => error.message,
    );
}
