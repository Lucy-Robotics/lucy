/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export interface ControlPort {
    readonly clientId: string;
    readonly currentControllerId: string;
    takeControl: () => void;
    releaseControl: () => void;
    onControllerChanged: (callback: (activeClientId: string) => void) => () => void;
    onControlRefused: (callback: (reason: string) => void) => () => void;
}

export const CONTROL_TIMEOUT_MS = 4000;
export const CONTROL_TIMEOUT_REASON = 'The robot did not hand over control in time: check that its boards are connected and powered.';
export const CONTROL_REFUSED_REASON = 'The robot refused control.';

export function ensureControl(port: ControlPort, timeoutMs = CONTROL_TIMEOUT_MS): Promise<string> {
    if (port.currentControllerId === port.clientId) return Promise.resolve('');
    return new Promise((resolve) => {
        const stops: (() => void)[] = [];
        const finish = (reason: string) => {
            stops.forEach((stop) => stop());
            resolve(reason);
        };
        const timer = setTimeout(() => finish(CONTROL_TIMEOUT_REASON), timeoutMs);
        stops.push(() => clearTimeout(timer));
        stops.push(
            port.onControllerChanged((id) => {
                if (id === port.clientId) finish('');
            }),
        );
        stops.push(port.onControlRefused((reason) => finish(reason || CONTROL_REFUSED_REASON)));
        port.takeControl();
    });
}

export function releaseOwnControl(port: ControlPort): void {
    if (port.currentControllerId === port.clientId) port.releaseControl();
}
