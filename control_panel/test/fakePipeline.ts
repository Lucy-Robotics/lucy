/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { fakeRosConnection } from './fakeRosConnection.ts';

type Goal = { op: string; id: string };

/** Answers each ConfigurePipeline goal of a fake connection with what `answer` returns, once it is there. */
export function fakePipeline(ros: ReturnType<typeof fakeRosConnection>, answer: () => Record<string, unknown> | Promise<Record<string, unknown>>): void {
    const connection = ros.bridge.rosConnection as unknown as {
        socket: { onmessage: ((event: { data: string }) => void) | null; close: () => void };
        callOnConnection: (message: Goal) => void;
    };
    connection.socket = { onmessage: null, close: () => undefined };
    const answerServices = connection.callOnConnection;
    connection.callOnConnection = (message) => {
        answerServices(message);
        if (message.op !== 'send_action_goal') return;
        void Promise.resolve(answer()).then((values) => connection.socket.onmessage?.({
            data: JSON.stringify({ op: 'action_result', id: message.id, result: true, values }),
        }));
    };
}
