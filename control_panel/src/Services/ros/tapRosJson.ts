/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type ROSLIB from 'roslib';

type Listener = (msg: Record<string, unknown>) => void;

const listeners = new WeakMap<WebSocket, Set<Listener>>();

function listenersOf(socket: WebSocket): Set<Listener> {
    const known = listeners.get(socket);
    if (known) return known;
    const added = new Set<Listener>();
    listeners.set(socket, added);
    const roslibHandler = socket.onmessage;
    socket.onmessage = (event: MessageEvent) => {
        try {
            roslibHandler?.call(socket, event);
        } catch {
            /* roslib */
        }
        if (!added.size || typeof event.data !== 'string' || !event.data) return;
        let msg: Record<string, unknown>;
        try {
            msg = JSON.parse(event.data) as Record<string, unknown>;
        } catch {
            return;
        }
        added.forEach((listener) => listener(msg));
    };
    return added;
}

/** Bridge JSON ops are not forwarded by roslib's SocketAdapter; tap the socket after roslib runs. */
export function tapRosJson(ros: ROSLIB.Ros, onJson: Listener): () => void {
    const socket = (ros as unknown as { socket?: WebSocket }).socket;
    if (!socket) return () => {};
    const added = listenersOf(socket);
    added.add(onJson);
    return () => { added.delete(onJson); };
}
