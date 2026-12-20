/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { RosService } from './ros.service.ts';

/** Settles like `answer`, or rejects when the link drops: roslib never settles a call whose socket closed. */
export function untilDisconnected<T>(answer: Promise<T>): Promise<T> {
    let stopWatching = () => {};
    const linkLost = new Promise<never>((_, reject) => {
        stopWatching = RosService.getInstance().onStatusChange((status) => {
            if (status === 'disconnected') reject(new Error('Connection to the ROS bridge lost before the answer.'));
        });
    });
    return Promise.race([answer, linkLost]).finally(stopWatching);
}
