/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { parseServerMessage, type ClientRequest, type ServerMessage } from './types.ts';

/**
 * One connection to lucyd, whatever carries it. The client only sees this
 * interface, so tests can drive it with a fake.
 */
export interface LucydTransport {
    send(message: ClientRequest): void;
    onMessage(callback: (message: ServerMessage) => void): void;
    onClose(callback: () => void): void;
    close(): void;
}

/** The WebSocket URL of the Vite ^/lucyd proxy, same origin as the page. */
export function lucydWebSocketUrl(): string {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${protocol}//${window.location.host}/lucyd`;
}

/** The only transport in production: a WebSocket through the Vite proxy. */
export class WebSocketTransport implements LucydTransport {
    private socket: WebSocket;
    /** Messages sent while the socket is still CONNECTING, flushed on open. */
    private queue: string[] = [];

    constructor(url: string = lucydWebSocketUrl()) {
        this.socket = new WebSocket(url);
        this.socket.onopen = () => {
            const queued = this.queue;
            this.queue = [];
            for (const text of queued) this.socket.send(text);
        };
        this.socket.onmessage = (event: MessageEvent) => {
            for (const callback of this.messageCallbacks) {
                let message: ServerMessage;
                try {
                    message = parseServerMessage(String(event.data));
                } catch {
                    continue; // ignore undecodable frames
                }
                callback(message);
            }
        };
        this.socket.onclose = () => {
            for (const callback of this.closeCallbacks) callback();
        };
    }

    private messageCallbacks: ((message: ServerMessage) => void)[] = [];
    private closeCallbacks: (() => void)[] = [];

    send(message: ClientRequest): void {
        const text = JSON.stringify(message);
        if (this.socket.readyState === WebSocket.OPEN) {
            this.socket.send(text);
        } else if (this.socket.readyState === WebSocket.CONNECTING) {
            this.queue.push(text);
        }
        // CLOSING/CLOSED: drop, the close handler drives the reconnection.
    }

    onMessage(callback: (message: ServerMessage) => void): void {
        this.messageCallbacks.push(callback);
    }

    onClose(callback: () => void): void {
        this.closeCallbacks.push(callback);
    }

    close(): void {
        this.socket.close();
    }
}
