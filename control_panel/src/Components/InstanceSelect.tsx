/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { Select, Tooltip } from 'antd';
import { useRobotInstancesContext } from '../contexts/RobotInstancesContext.tsx';

export const InstanceSelect: React.FC = () => {
    const robots = useRobotInstancesContext();
    if (robots.instances.length < 2) return null;
    return (
        <Tooltip title="Active robot instance">
            <Select
                size="small"
                style={{ minWidth: 140 }}
                placeholder="default stack"
                allowClear
                value={robots.selected}
                onChange={(value) => robots.select(value)}
                options={robots.instances.map((entry) => ({
                    value: entry.instance,
                    label: `${entry.instance}${entry.arg ? ` (${entry.arg})` : ''}`,
                }))}
            />
        </Tooltip>
    );
};
