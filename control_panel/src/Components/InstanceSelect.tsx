/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { Select, Tooltip } from 'antd';
import { useRobotInstancesContext } from '../contexts/RobotInstancesContext.tsx';

/** Active robot instance picker: the one the ROS bridge connects to. */
export const InstanceSelect: React.FC = () => {
    const robots = useRobotInstancesContext();
    if (robots.instances.length === 0) return null;
    return (
        <Tooltip title="Active robot instance">
            <Select
                size="small"
                style={{ minWidth: 140 }}
                placeholder="legacy rosbridge"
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
