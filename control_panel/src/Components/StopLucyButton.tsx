/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef } from 'react';
import ROSLIB from 'roslib';
import { Button, Tooltip } from 'antd';
import { PoweroffOutlined } from '@ant-design/icons';
import { RosService } from '../Services/ros/ros.service.ts';

const STOP_TOPIC = '/lucy/stop';
export const STOPPED_KEY = 'lucy-stopped';

export function StopLucyButton({ isConnected }: { isConnected: boolean }) {
    const topicRef = useRef<ROSLIB.Topic | null>(null);

    useEffect(() => {
        const ros = RosService.getInstance().rosConnection;
        if (!isConnected || !ros) return;
        sessionStorage.removeItem(STOPPED_KEY);
        const topic = new ROSLIB.Topic({ ros, name: STOP_TOPIC, messageType: 'std_msgs/msg/String' });
        topic.advertise();
        topicRef.current = topic;
        return () => {
            topic.unadvertise();
            topicRef.current = null;
        };
    }, [isConnected]);

    const stop = () => {
        sessionStorage.setItem(STOPPED_KEY, '1');
        topicRef.current?.publish(new ROSLIB.Message({ data: 'stop' }));
    };

    return (
        <Tooltip title={isConnected ? 'Stop Lucy' : 'Lucy is not connected'}>
            <Button
                className="nav-item-btn stop-lucy-btn"
                aria-label="Stop Lucy"
                icon={<PoweroffOutlined />}
                disabled={!isConnected}
                onClick={stop}
            />
        </Tooltip>
    );
}
