/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef } from 'react';
import ROSLIB from 'roslib';
import { Button, Tooltip } from 'antd';
import { PoweroffOutlined } from '@ant-design/icons';
import { useRobotInstancesContext } from '../contexts/RobotInstancesContext.tsx';
import { stopOrder } from '../Services/lucyd/launch.ts';
import { RosService } from '../Services/ros/ros.service.ts';

const STOP_TOPIC = '/lucy/stop';

export function StopLucyButton({ isConnected }: { isConnected: boolean }) {
    const topicRef = useRef<ROSLIB.Topic | null>(null);
    const { client, status, modules, expectClose } = useRobotInstancesContext();
    const lucydUnits = client && status === 'connected' ? stopOrder(modules) : [];
    const canStop = isConnected || lucydUnits.length > 0;

    useEffect(() => {
        const ros = RosService.getInstance().rosConnection;
        if (!isConnected || !ros) return;
        const topic = new ROSLIB.Topic({ ros, name: STOP_TOPIC, messageType: 'std_msgs/msg/String' });
        topic.advertise();
        topicRef.current = topic;
        return () => {
            topic.unadvertise();
            topicRef.current = null;
        };
    }, [isConnected]);

    const stop = () => {
        expectClose();
        if (client && lucydUnits.length > 0) {
            for (const unit of lucydUnits) {
                client.request({ cmd: 'stop', unit }).catch((error: unknown) => console.warn(`lucyd did not confirm stopping ${unit}:`, error));
            }
            return;
        }
        topicRef.current?.publish(new ROSLIB.Message({ data: 'stop' }));
    };

    return (
        <Tooltip title={canStop ? 'Stop Lucy' : 'Lucy is not connected'}>
            <Button
                className="nav-item-btn stop-lucy-btn"
                aria-label="Stop Lucy"
                icon={<PoweroffOutlined />}
                disabled={!canStop}
                onClick={stop}
            />
        </Tooltip>
    );
}
