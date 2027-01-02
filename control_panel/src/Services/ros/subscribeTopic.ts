/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { RosService } from './ros.service.ts';

interface RawRos {
    idCounter: number;
    on(event: string, listener: (msg: unknown) => void): void;
    off(event: string, listener: (msg: unknown) => void): void;
    callOnConnection(message: Record<string, unknown>): void;
}

export function subscribeTopic<T>(
    name: string,
    messageType: string,
    onMessage: (msg: T) => void,
    { latched = false, throttleMs = 0 }: { latched?: boolean; throttleMs?: number } = {},
): () => void {
    const rosService = RosService.getInstance();
    let stop: (() => void) | null = null;
    const connect = () => {
        stop?.();
        stop = null;
        const ros = rosService.rosConnection as unknown as RawRos | null;
        if (!rosService.isConnected || !ros) return;
        const id = `subscribe:${name}:${++ros.idCounter}`;
        const listener = (msg: unknown) => onMessage(msg as T);
        ros.on(name, listener);
        ros.callOnConnection({
            op: 'subscribe',
            id,
            topic: name,
            type: messageType,
            throttle_rate: throttleMs,
            ...(latched && { qos: { durability: 'transient_local', reliability: 'reliable', depth: 1 } }),
        });
        stop = () => {
            ros.off(name, listener);
            ros.callOnConnection({ op: 'unsubscribe', id, topic: name });
        };
    };
    const off = rosService.onStatusChange(connect);
    connect();
    return () => {
        off();
        stop?.();
    };
}
