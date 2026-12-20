/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { Descriptions, Tag } from 'antd';
import { formatReading, isLive, type BoardSensors } from './sensorsModel.ts';

export const BoardSensorsCard: React.FC<{ sensors: BoardSensors | undefined }> = ({ sensors }) => {
    if (!sensors) {
        return <Tag>Sensors not exported by the running robot</Tag>;
    }
    return (
        <div>
            <Tag color={isLive(sensors) ? 'green' : 'orange'}>
                {isLive(sensors) ? 'Board reporting' : 'Waiting for the board'}
            </Tag>
            <Descriptions size="small" column={3} style={{ marginTop: 8 }}>
                <Descriptions.Item label="Supply">{formatReading(sensors.voltage, 'V')}</Descriptions.Item>
                <Descriptions.Item label="Current">{formatReading(sensors.current, 'A')}</Descriptions.Item>
                <Descriptions.Item label="Core">{formatReading(sensors.temperature, '°C', 1)}</Descriptions.Item>
                {sensors.inputs.map((value, input) => (
                    <Descriptions.Item key={input} label={`Input ${input}`}>
                        {formatReading(value, 'V')}
                    </Descriptions.Item>
                ))}
            </Descriptions>
        </div>
    );
};
