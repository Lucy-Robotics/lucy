/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef, useState } from 'react';
import ROSLIB from 'roslib';
import { Button, Space, Tooltip, Typography } from 'antd';
import { PoweroffOutlined } from '@ant-design/icons';
import { MovableModal } from './MovableModal.tsx';
import { RosService } from '../Services/ros/ros.service.ts';
import { UI_BORDER_SOFT, UI_COLOR_TRANSPARENT, UI_TEXT_PRIMARY_ON_DARK, UI_TEXT_SUBTLE, UI_WARNING } from '../Constants/uiTheme.ts';

const { Text } = Typography;

const STOP_TOPIC = '/lucy/stop';

export function StopLucyButton({ isConnected }: { isConnected: boolean }) {
    const [confirming, setConfirming] = useState(false);
    const topicRef = useRef<ROSLIB.Topic | null>(null);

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
        setConfirming(false);
        topicRef.current?.publish(new ROSLIB.Message({ data: 'stop' }));
    };

    return (
        <>
            <Tooltip title={isConnected ? 'Stop Lucy' : 'Lucy is not connected'}>
                <Button
                    className="nav-item-btn"
                    aria-label="Stop Lucy"
                    icon={<PoweroffOutlined />}
                    disabled={!isConnected}
                    onClick={() => setConfirming(true)}
                />
            </Tooltip>
            <MovableModal
                modalName="STOP LUCY?"
                isVisible={confirming}
                onClose={() => setConfirming(false)}
                centered
                initialSize={{ w: 460, h: 240 }}
                header={<PoweroffOutlined style={{ color: UI_WARNING }} />}
                footer={[
                    <Button key="stop" type="primary" danger icon={<PoweroffOutlined />} onClick={stop}>
                        Stop Lucy
                    </Button>,
                    <Button
                        key="cancel"
                        onClick={() => setConfirming(false)}
                        style={{ backgroundColor: UI_COLOR_TRANSPARENT, borderColor: UI_BORDER_SOFT, color: UI_TEXT_PRIMARY_ON_DARK }}
                    >
                        Cancel
                    </Button>,
                ]}
            >
                <Space direction="vertical" style={{ width: '100%' }} size="middle">
                    <Text style={{ color: UI_TEXT_PRIMARY_ON_DARK }}>Stop Lucy? The robot and the panel stop.</Text>
                    <Text style={{ color: UI_TEXT_SUBTLE }}>Start it again from the Lucy launcher.</Text>
                </Space>
            </MovableModal>
        </>
    );
}
