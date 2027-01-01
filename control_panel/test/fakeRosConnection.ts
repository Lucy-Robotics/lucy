/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act } from './react-harness.ts';
import ROSLIB from 'roslib';
import { RosService } from '../src/Services/ros/ros.service.ts';
import type { ConnectionStatus } from '../src/Services/ros/ros.service.ts';
import { HARDWARE_CONFIG, HARDWARE_YAML } from './fixtures/backendReplies.ts';

export { HARDWARE_YAML };

interface SentMessage {
    op: string;
    id?: string;
    topic?: string;
    service?: string;
    msg?: { data: string };
    args?: Record<string, unknown>;
    action?: string;
    throttle_rate?: number;
}

type BridgeInternals = {
    ros: ROSLIB.Ros | null;
    setConnectionStatus: (status: ConnectionStatus) => void;
};

/** A service whose answer is undefined never answers, one whose answer is an Error fails with it. */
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
            if (values === undefined) return;
            const reply = values instanceof Error ? { result: false, values: values.message } : { result: true, values };
            queueMicrotask(() => ros.emit(message.id!, reply));
        } else if (message.op === 'call_service' && message.service?.endsWith('get')) {
            const values = HARDWARE_CONFIG(hardwareYaml);
            queueMicrotask(() => ros.emit(message.id!, { result: true, values }));
        }
    };
    internals.ros = ros;

    return {
        bridge,
        sentMessages: (op: string) => sent.filter((message) => message.op === op),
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
