/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act } from './react-harness.ts';
import ROSLIB from 'roslib';
import { RosService } from '../src/Services/ros/ros.service.ts';
import type { ConnectionStatus } from '../src/Services/ros/ros.service.ts';

export const HARDWARE_YAML = `
boards:
  head:
    controller: { name: head_controller }
actuators:
  - { id: neck, board: head, urdf_joint: neck_joint, virtual_pin: 0 }
`;

interface SentMessage {
    op: string;
    id?: string;
    topic?: string;
    service?: string;
    msg?: { data: string };
    args?: Record<string, unknown>;
    throttle_rate?: number;
}

type BridgeInternals = {
    ros: ROSLIB.Ros | null;
    setConnectionStatus: (status: ConnectionStatus) => void;
};

export function fakeRosConnection({ hardwareYaml = HARDWARE_YAML, services = {} as Record<string, unknown> } = {}) {
    const bridge = RosService.getInstance();
    const internals = bridge as unknown as BridgeInternals;
    const ros = new ROSLIB.Ros({});
    const sent: SentMessage[] = [];

    ros.callOnConnection = (message: SentMessage) => {
        sent.push(message);
        if (message.op === 'call_service' && message.service! in services) {
            const answer = services[message.service!];
            const values = typeof answer === 'function' ? answer(message.args) : answer;
            queueMicrotask(() => ros.emit(message.id!, { result: true, values }));
        } else if (message.op === 'call_service' && message.service?.endsWith('get')) {
            const values = { success: true, robot_package: 'inmoov_urdf', config_yaml: hardwareYaml, config_name: 'active' };
            queueMicrotask(() => ros.emit(message.id!, { result: true, values }));
        }
    };
    internals.ros = ros;

    return {
        bridge,
        operations: () => sent.map((message) => `${message.op} ${message.topic ?? message.service}`),
        published: (topic: string) => sent
            .filter((message) => message.op === 'publish' && message.topic === topic)
            .map((message) => message.msg!.data),
        publishedMessages: (topic: string) => sent
            .filter((message) => message.op === 'publish' && message.topic === topic)
            .map((message) => message.msg as unknown),
        subscribeRequest: (topic: string) => sent.find((message) => message.op === 'subscribe' && message.topic === topic),
        serviceCalls: (service: string) => sent
            .filter((message) => message.op === 'call_service' && message.service === service)
            .map((message) => message.args),
        receive: (topic: string, data: unknown) => act(async () => {
            ros.emit(topic, { data: typeof data === 'string' ? data : JSON.stringify(data) });
        }),
        receiveMessage: (topic: string, message: unknown) => act(async () => {
            ros.emit(topic, message);
        }),
        setConnection: (status: ConnectionStatus) => act(async () => internals.setConnectionStatus(status)),
    };
}
