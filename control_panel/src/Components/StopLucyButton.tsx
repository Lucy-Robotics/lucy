/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef } from 'react';
import ROSLIB from 'roslib';
import { Button, Tooltip } from 'antd';
import { PoweroffOutlined } from '@ant-design/icons';
import { useRobotInstancesContext } from '../contexts/RobotInstancesContext.tsx';
import { useIsSwitchHeld } from '../contexts/SwitchHoldContext.tsx';
import { useHeld } from '../hooks/useSwitchHold.ts';
import { stopOrder } from '../Services/lucyd/launch.ts';
import { RosService } from '../Services/ros/ros.service.ts';

const STOP_TOPIC = '/lucy/stop';
export const STOPPED_KEY = 'lucy-stopped';

export function StopLucyButton({ isConnected }: { isConnected: boolean }) {
    const topicRef = useRef<ROSLIB.Topic | null>(null);
    const { client, status, modules } = useRobotInstancesContext();
    const lucydUnits = client && status === 'connected' ? stopOrder(modules) : [];
    const canStop = isConnected || lucydUnits.length > 0;
    const looksStoppable = useHeld(canStop, useIsSwitchHeld());

    useEffect(() => {
        if (status === 'connected') sessionStorage.removeItem(STOPPED_KEY);
    }, [status]);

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
        if (!canStop) return;
        sessionStorage.setItem(STOPPED_KEY, '1');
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
                disabled={!looksStoppable}
                aria-disabled={!canStop}
                onClick={stop}
            />
        </Tooltip>
    );
}
