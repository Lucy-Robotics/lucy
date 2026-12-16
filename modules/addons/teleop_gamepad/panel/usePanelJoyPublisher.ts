/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef } from 'react';
import ROSLIB from 'roslib';
import { RosBridgeService } from '@panel/Services/ros/ros.service.ts';
import type { JoyState } from './bindings.ts';

export const PANEL_JOY_TOPIC = '/lucy/teleop_gamepad/panel_joy';
// The node stops the car when this topic is silent for 0.2 s.
export const PUBLISH_PERIOD_MS = 50;

/** Publishes `joy` at 20 Hz while it is not null, then `released` once. */
export function usePanelJoyPublisher(joy: JoyState | null, released: JoyState) {
    const latest = useRef({ joy, released });
    latest.current = { joy, released };
    const live = joy !== null;

    useEffect(() => {
        if (!live) return;
        const service = RosBridgeService.getInstance();
        let topic: { ros: ROSLIB.Ros; topic: ROSLIB.Topic } | null = null;
        const send = (message: JoyState) => {
            const ros = service.rosConnection;
            if (!ros || !service.isConnected) return;
            if (topic?.ros !== ros) {
                topic = { ros, topic: new ROSLIB.Topic({ ros, name: PANEL_JOY_TOPIC, messageType: 'sensor_msgs/msg/Joy' }) };
            }
            topic.topic.publish(new ROSLIB.Message(message));
        };
        const tick = () => latest.current.joy && send(latest.current.joy);
        tick();
        const timer = window.setInterval(tick, PUBLISH_PERIOD_MS);
        return () => {
            window.clearInterval(timer);
            send(latest.current.released);
        };
    }, [live]);
}
