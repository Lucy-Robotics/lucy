/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useState } from 'react';
import ROSLIB from 'roslib';
import { RosService } from '../Services/ros/ros.service';
import { parseLucyModules } from '../Utils/lucyModules';
import type { LucyModules } from '../Utils/lucyModules';

const MODULES_TOPIC = '/lucy/modules';

export function useLucyModules(isConnected: boolean): LucyModules | null {
    const [modules, setModules] = useState<LucyModules | null>(null);

    useEffect(() => {
        if (!isConnected) {
            setModules(null);
            return;
        }
        const ros = RosService.getInstance().rosConnection;
        if (!ros) return;

        const topic = new ROSLIB.Topic({ ros, name: MODULES_TOPIC, messageType: 'std_msgs/msg/String' });
        let last: unknown;
        topic.subscribe((msg: ROSLIB.Message) => {
            const data = (msg as unknown as { data?: unknown }).data;
            if (data === last) return;
            last = data;
            setModules(parseLucyModules(data));
        });
        return () => topic.unsubscribe();
    }, [isConnected]);

    return modules;
}
