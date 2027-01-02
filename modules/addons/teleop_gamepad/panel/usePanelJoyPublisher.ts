/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef } from 'react';
import ROSLIB from 'roslib';
import { RosService } from '@panel/Services/ros/ros.service.ts';
import type { JoyState } from './bindings.ts';
import { pacedSender } from './pacedSender.ts';

export const PANEL_JOY_TOPIC = '/lucy/teleop_gamepad/panel_joy';

/** This page's own clock: the node uses it to ignore inputs the network held back. */
function pageStamp() {
    const ms = performance.timeOrigin + performance.now();
    return { stamp: { sec: Math.floor(ms / 1000), nanosec: Math.floor((ms % 1000) * 1e6) }, frame_id: '' };
}

/** Publishes `joy` as soon as it changes and at 20 Hz while it is not null, then `released` once. */
export function usePanelJoyPublisher(joy: JoyState | null, released: JoyState) {
    const latest = useRef({ joy, released });
    latest.current = { joy, released };
    const sender = useRef<ReturnType<typeof pacedSender> | null>(null);
    const live = joy !== null;

    useEffect(() => {
        if (!live) return;
        const service = RosService.getInstance();
        let topic: { ros: ROSLIB.Ros; topic: ROSLIB.Topic } | null = null;
        const send = (message: JoyState) => {
            const ros = service.rosConnection;
            if (!ros || !service.isConnected) return;
            if (topic?.ros !== ros) {
                topic = { ros, topic: new ROSLIB.Topic({ ros, name: PANEL_JOY_TOPIC, messageType: 'sensor_msgs/msg/Joy' }) };
            }
            topic.topic.publish(new ROSLIB.Message({ header: pageStamp(), ...message }));
        };
        const paced = pacedSender(() => latest.current.joy && send(latest.current.joy));
        sender.current = paced;
        return () => {
            paced.stop();
            sender.current = null;
            send(latest.current.released);
        };
    }, [live]);

    useEffect(() => sender.current?.changed(), [joy]);
}
