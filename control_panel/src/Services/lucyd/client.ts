/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { WebSocketTransport, type LucydTransport } from './transport.ts';
import { PROTO_VERSION, type ClientRequest, type Command, type LucydEvent, type Reply, type ServerMessage } from './types.ts';

export type LucydConnectionStatus = 'connecting' | 'connected' | 'unreachable';

export interface LucydClientOptions {
    /** Defaults to a WebSocket through the Vite ^/lucyd proxy. */
    transportFactory?: () => LucydTransport;
    /** Delay before reconnect attempt `attempt` (0-based). Default: 500ms doubling, capped at 10s. */
    reconnectDelayMs?: (attempt: number) => number;
    /** Timer used for the reconnect delay; defaults to setTimeout. */
    schedule?: (delayMs: number, callback: () => void) => void;
}

const HANDSHAKE_TIMEOUT_MS = 5000;

/**
 * Speaks the lucyd protocol over a LucydTransport: requests correlated by id,
 * a `hello` that checks PROTO_VERSION, a `subscribe`, and reconnection with a
 * growing delay when lucyd goes away.
 */
export class LucydClient {
    private transport?: LucydTransport;
    private nextId = 0;
    private pending = new Map<number, { resolve: (reply: Reply) => void; reject: (error: string) => void }>();
    private eventCallbacks: ((event: LucydEvent) => void)[] = [];
    private statusCallbacks: ((status: LucydConnectionStatus) => void)[] = [];
    private errorCallbacks: ((error: string) => void)[] = [];
    private status: LucydConnectionStatus = 'unreachable';
    private attempt = 0;
    private stopped = false;
    private startPromise?: Promise<void>;
    private startResolve?: () => void;

    constructor(private options: LucydClientOptions = {}) {}

    /** Connect and resolve once hello+subscribe succeeded. Later drops reconnect in the background. */
    start(): Promise<void> {
        if (!this.startPromise) {
            this.startPromise = new Promise((resolve) => {
                this.startResolve = resolve;
            });
            this.connect();
        }
        return this.startPromise;
    }

    stop(): void {
        this.stopped = true;
        this.rejectPending('lucyd client stopped');
        this.transport?.close();
        this.transport = undefined;
    }

    getStatus(): LucydConnectionStatus {
        return this.status;
    }

    /** Send a command. Rejects immediately when not connected. */
    request(command: Command): Promise<Reply> {
        if (this.status !== 'connected' || !this.transport) {
            return Promise.reject(new Error('lucyd is unreachable'));
        }
        return this.requestRaw(command);
    }

    onEvent(callback: (event: LucydEvent) => void): () => void {
        this.eventCallbacks.push(callback);
        return () => {
            this.eventCallbacks = this.eventCallbacks.filter((entry) => entry !== callback);
        };
    }

    onStatusChange(callback: (status: LucydConnectionStatus) => void): void {
        this.statusCallbacks.push(callback);
    }

    onError(callback: (error: string) => void): void {
        this.errorCallbacks.push(callback);
    }

    private requestRaw(command: Command): Promise<Reply> {
        const id = ++this.nextId;
        const request = { id, ...command } as ClientRequest;
        return new Promise((resolve, reject) => {
            this.pending.set(id, { resolve, reject });
            this.transport?.send(request);
        });
    }

    private connect(): void {
        if (this.stopped) return;
        this.setStatus('connecting');
        const transport = this.transportFactory();
        this.transport = transport;
        transport.onMessage((message) => this.onMessage(message));
        transport.onClose(() => {
            if (this.transport === transport) this.onClose();
        });
        // The handshake can hang if the peer never answers: give up and retry.
        // (Skipped when the caller injects its own scheduler, e.g. in tests.)
        const handshakeTimer = this.options.schedule
            ? undefined
            : setTimeout(() => {
                  if (this.status === 'connecting') transport.close();
              }, HANDSHAKE_TIMEOUT_MS);
        void this
            .requestRaw({ cmd: 'hello', proto: PROTO_VERSION })
            .then((reply) => {
                if (reply.kind !== 'hello') throw new Error('lucyd did not answer hello');
                if (reply.proto !== PROTO_VERSION) {
                    throw new Error(`lucyd speaks protocol v${reply.proto}, this panel expects v${PROTO_VERSION}`);
                }
                return this.requestRaw({ cmd: 'subscribe' });
            })
            .then(() => {
                if (handshakeTimer) clearTimeout(handshakeTimer);
                this.attempt = 0;
                this.setStatus('connected');
                this.startResolve?.();
            })
            .catch((error: unknown) => {
                if (handshakeTimer) clearTimeout(handshakeTimer);
                const message = error instanceof Error ? error.message : String(error);
                for (const callback of this.errorCallbacks) callback(message);
                transport.close();
            });
    }

    private onMessage(message: ServerMessage): void {
        if (message.type === 'response') {
            const pending = this.pending.get(message.id);
            if (!pending) return;
            this.pending.delete(message.id);
            if (message.error !== undefined) pending.reject(message.error);
            else if (message.reply) pending.resolve(message.reply);
            else pending.reject('empty response from lucyd');
            return;
        }
        const { type, ...event } = message;
        if (type !== 'event') return;
        for (const callback of this.eventCallbacks) callback(event);
    }

    private onClose(): void {
        if (this.stopped) return;
        this.rejectPending('lucyd connection closed');
        this.setStatus('unreachable');
        const delay = this.reconnectDelay(this.attempt++);
        this.schedule(delay, () => this.connect());
    }

    private reconnectDelay(attempt: number): number {
        if (this.options.reconnectDelayMs) return this.options.reconnectDelayMs(attempt);
        return Math.min(500 * 2 ** attempt, 10_000);
    }

    private schedule(delayMs: number, callback: () => void): void {
        if (this.options.schedule) this.options.schedule(delayMs, callback);
        else setTimeout(callback, delayMs);
    }

    private rejectPending(reason: string): void {
        for (const pending of this.pending.values()) pending.reject(reason);
        this.pending.clear();
    }

    private setStatus(status: LucydConnectionStatus): void {
        if (this.status === status) return;
        this.status = status;
        for (const callback of this.statusCallbacks) callback(status);
    }

    private transportFactory(): LucydTransport {
        return this.options.transportFactory ? this.options.transportFactory() : new WebSocketTransport();
    }
}
