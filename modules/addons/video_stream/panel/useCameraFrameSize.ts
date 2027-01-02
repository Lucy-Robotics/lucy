/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import { useTopic } from '@panel/hooks/useTopic.ts';
import { callRosService } from '@panel/Services/ros/callRosService.ts';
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

async function setFrameSize(width: number, height: number): Promise<string | null> {
    if (!RosService.getInstance().rosConnection) return 'Not connected to the robot.';
    const integer = (name: string, value: number) => ({ name, value: { type: PARAMETER_INTEGER, integer_value: value } });
    return callRosService<{ result: { successful: boolean; reason: string } }>(
        SET_PARAMETERS_ATOMICALLY_SERVICE,
        'rcl_interfaces/srv/SetParametersAtomically',
        { parameters: [integer('width', width), integer('height', height)] },
    ).then(
        ({ result }) => (result.successful ? null : result.reason || 'The camera refused this resolution.'),
        (error: Error) => error.message,
    );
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
