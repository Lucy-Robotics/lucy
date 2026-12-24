/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import ROSLIB from 'roslib';
import { RosService } from './ros.service.ts';
import { untilDisconnected } from './untilDisconnected.ts';

export function callRosService<T>(
    name: string,
    serviceType: string,
    request: Record<string, unknown>,
    { timeoutMs, failure = `Service ${name} failed.` }: { timeoutMs?: number; failure?: string } = {},
): Promise<T> {
    const ros = RosService.getInstance().rosConnection;
    if (!ros) return Promise.reject(new Error('ROS bridge is not connected.'));
    return untilDisconnected(new Promise<T>((resolve, reject) => {
        const timer = timeoutMs === undefined ? undefined : setTimeout(
            () => reject(new Error(`Service ${name} timed out after ${timeoutMs}ms`)),
            timeoutMs,
        );
        new ROSLIB.Service({ ros, name, serviceType }).callService(
            new ROSLIB.ServiceRequest(request),
            (response: T) => { clearTimeout(timer); resolve(response); },
            (error: string) => { clearTimeout(timer); reject(new Error(error || failure)); },
        );
    }));
}
