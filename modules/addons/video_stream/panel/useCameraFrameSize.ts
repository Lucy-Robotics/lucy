/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import ROSLIB from 'roslib';
import { useTopic } from '@panel/hooks/useTopic.ts';
import { RosService } from '@panel/Services/ros/ros.service.ts';

export const FRAME_SIZE_TOPIC = '/camera_publisher/frame_size';
export const SET_PARAMETERS_ATOMICALLY_SERVICE = '/camera_publisher/set_parameters_atomically';
const PARAMETER_INTEGER = 2;

interface FrameSize {
    topic: string;
    width: number;
    height: number;
    sizes: [number, number][];
}

const sizeLabel = (width: number, height: number) => `${width}x${height}`;

function setFrameSize(width: number, height: number): Promise<string | null> {
    const ros = RosService.getInstance().rosConnection;
    if (!ros) return Promise.resolve('Not connected to the robot.');
    const integer = (name: string, value: number) => ({ name, value: { type: PARAMETER_INTEGER, integer_value: value } });
    return new Promise((resolve) => new ROSLIB.Service({
        ros,
        name: SET_PARAMETERS_ATOMICALLY_SERVICE,
        serviceType: 'rcl_interfaces/srv/SetParametersAtomically',
    }).callService(
        new ROSLIB.ServiceRequest({ parameters: [integer('width', width), integer('height', height)] }),
        ({ result }: { result: { successful: boolean; reason: string } }) =>
            resolve(result.successful ? null : result.reason || 'The camera refused this resolution.'),
        resolve,
    ));
}

export function useCameraFrameSize(topic: string | undefined) {
    const [frameSize, setFrameSizeStatus] = useState<FrameSize | null>(null);
    const [error, setError] = useState<string | null>(null);

    useTopic<{ data: string }>(FRAME_SIZE_TOPIC, 'std_msgs/msg/String', true, (msg) => {
        try {
            setFrameSizeStatus(JSON.parse(msg.data) as FrameSize);
        } catch {
            setFrameSizeStatus(null);
        }
    }, { latched: true });

    const sizes = frameSize && frameSize.topic === topic ? frameSize.sizes : [];
    const active = frameSize ? sizeLabel(frameSize.width, frameSize.height) : null;
    const options = sizes.map(([width, height]) => ({ value: sizeLabel(width, height), label: sizeLabel(width, height) }));

    const change = async (value: string) => {
        const [width, height] = value.split('x').map(Number);
        setError(await setFrameSize(width, height));
    };

    return {
        options,
        value: options.some((option) => option.value === active) ? active : null,
        offered: sizes.length > 1,
        error,
        change,
    };
}
