/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/* eslint-disable @typescript-eslint/no-explicit-any */

import ROSLIB from 'roslib';
import { logger } from "../../Utils/logger.utils.ts";
import { Diagnostics } from "../diagnostics.service.ts";
import { rosBridgeReachable } from './rosBridgeProbe.ts';

export type ConnectionStatus = 'disconnected' | 'connecting' | 'connected';

export const ROS_URL_KEY = 'rosBridgeUrl';

/**
 * roslib forwards the raw websocket `error` Event when the bridge is
 * unreachable, which stringifies as "[object Event]" — useless for users.
 * Turn it into actionable guidance that points at the Lucy bringup launch.
 */
function describeRosBridgeFailure(error: unknown, url: string, opts?: { timeout?: boolean }): string {
    const detail = (() => {
        if (opts?.timeout) return `timed out after ${RosBridgeService.CONNECTION_TIMEOUT_MS / 1000}s`;
        if (error instanceof Error) return error.message;
        if (typeof error === 'string') return error;
        if (error && typeof error === 'object' && 'type' in error) {
            const evt = error as Event;
            return evt.type === 'error' ? 'WebSocket error' : evt.type;
        }
        return '';
    })();
    const suffix = detail ? ` (${detail})` : '';
    return [
        `Could not reach the ROS bridge at ${url}${suffix}.`
    ].join('\n');
}

export function getOriginRosUrl(): string {
    if (typeof window === 'undefined') {
        throw new Error('Window is undefined');
    }
    return `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}/rosbridge`;
}

export function getDefaultRosUrl(): string {
    if (typeof window === 'undefined') {
        throw new Error('Window is undefined');
    }
    const meta: string = import.meta.env.VITE_OVERRIDE_ROS_BRIDGE_SERVER_URL;
    if (meta) {
        return meta
    }

    const stored = localStorage.getItem(ROS_URL_KEY);
    if (stored) {
        return stored;
    }

    return getOriginRosUrl();
}

/** A connect() dropped on purpose (disconnect() or a newer target): callers must not report it or retry. */
export class ConnectionCancelledError extends Error {
    readonly code = 'cancelled';
    constructor(message = 'Connection cancelled') {
        super(message);
        this.name = 'ConnectionCancelledError';
    }
}

export function isConnectionCancelled(error: unknown): boolean {
    return error instanceof ConnectionCancelledError;
}

class RosBridgeService {
    private static instance: RosBridgeService;
    private ros: ROSLIB.Ros | null = null;
    private _connectionStatus: ConnectionStatus = 'disconnected';
    private url: string;
    private connectionTimeout: NodeJS.Timeout | null = null;
    private statusListeners: ((status: ConnectionStatus) => void)[] = [];
    private urlListeners: ((url: string) => void)[] = [];
    private pendingConnectReject: ((reason: Error) => void) | null = null;
    private pendingProbes = new Map<string, Promise<boolean>>();
    /** Bumped by every connect() and disconnect(): a connect that awaited a probe only goes on if still the latest. */
    private connectGeneration = 0;
    /** The connect() currently probing: a second request for the same URL joins it. */
    private probing: { url: string; generation: number; promise: Promise<void> } | null = null;
    static readonly CONNECTION_TIMEOUT_MS = 10000; // 10 seconds

    private constructor() {
        this.url = getDefaultRosUrl();
    }

    private setConnectionStatus(status: ConnectionStatus) {
        if (this._connectionStatus !== status) {
            this._connectionStatus = status;
            this.statusListeners.forEach(listener => listener(status));
            logger(`ROS Bridge Status: ${status}`);
        }
    }

    private createConnection(): ROSLIB.Ros {
        const ros = new ROSLIB.Ros({
            url: this.url
        });

        // A replaced socket still emits `close`/`error` later: it must not touch the
        // status or the timeout of the connection that superseded it.
        const isCurrent = () => this.ros === ros;

        ros.on('connection', () => {
            if (!isCurrent()) return;
            logger('Connected to ROS bridge.');
            Diagnostics.record('connection', 'socket', 'ok', `open to ${this.url}`);
            this.clearConnectionTimeout();
            this.setConnectionStatus('connected');
        });

        ros.on('error', (error: any) => {
            if (!isCurrent()) return;
            logger(`Error connecting to ROS bridge: ${error}`);
            Diagnostics.record('connection', 'socket', 'error', describeRosBridgeFailure(error, this.url));
            this.clearConnectionTimeout();
            this.setConnectionStatus('disconnected');
        });

        ros.on('close', () => {
            if (!isCurrent()) return;
            logger('ROS bridge connection closed.');
            Diagnostics.resetConnection();
            Diagnostics.record('connection', 'socket', 'error', 'connection closed');
            this.clearConnectionTimeout();
            this.setConnectionStatus('disconnected');
            this.pendingConnectReject?.(new Error(describeRosBridgeFailure('connection closed', this.url)));
        });

        return ros;
    }

    private clearConnectionTimeout() {
        if (this.connectionTimeout) {
            clearTimeout(this.connectionTimeout);
            this.connectionTimeout = null;
        }
    }

    private startConnectionTimeout() {
        this.clearConnectionTimeout();
        this.connectionTimeout = setTimeout(() => {
            logger('Connection timeout reached');
            this.setConnectionStatus('disconnected');
            if (this.ros) {
                this.ros.close();
                this.ros = null;
            }
            if (this.pendingConnectReject) {
                this.pendingConnectReject(
                    new Error(describeRosBridgeFailure(null, this.url, { timeout: true })),
                );
                this.pendingConnectReject = null;
            }
        }, RosBridgeService.CONNECTION_TIMEOUT_MS);
    }

    static getInstance(): RosBridgeService {
        if (!RosBridgeService.instance) {
            RosBridgeService.instance = new RosBridgeService();
        }
        return RosBridgeService.instance;
    }

    get rosConnection(): ROSLIB.Ros | null {
        return this.ros;
    }

    get connectionStatus(): ConnectionStatus {
        return this._connectionStatus;
    }

    get isConnected(): boolean {
        return this._connectionStatus === 'connected';
    }

    get currentUrl(): string {
        return this.url;
    }

    /** Notified when the target URL changes, even while the status stays 'disconnected'. */
    onUrlChange(callback: (url: string) => void): () => void {
        this.urlListeners.push(callback);
        return () => {
            this.urlListeners = this.urlListeners.filter(listener => listener !== callback);
        };
    }

    private setUrl(url: string) {
        if (this.url === url) return;
        this.url = url;
        this.urlListeners.forEach(listener => listener(url));
    }

    onStatusChange(callback: (status: ConnectionStatus) => void): () => void {
        this.statusListeners.push(callback);
        return () => {
            this.statusListeners = this.statusListeners.filter(listener => listener !== callback);
        };
    }

    /**
     * Node names currently publishing `topic`, via the `rosapi/publishers`
     * service. We check publishers (not topic existence) because our own
     * viewer subscribes through rosbridge, which makes a topic appear even
     * when nothing publishes it — a subscription is not a publisher.
     *
     * roslib service calls never time out, so we bound it ourselves and reject
     * with the likely cause if `rosapi` is missing or silent.
     */
    async getPublishers(topic: string, timeoutMs = 5000): Promise<string[]> {
        return new Promise((resolve, reject) => {
            if (!this.ros || this._connectionStatus !== 'connected') {
                reject(new Error('ROS bridge is not connected'));
                return;
            }
            const service = new ROSLIB.Service({
                ros: this.ros,
                name: '/rosapi/publishers',
                serviceType: 'rosapi/Publishers',
            });
            const timer = setTimeout(
                () => reject(new Error('rosapi/publishers did not respond — is the rosapi node running?')),
                timeoutMs,
            );
            service.callService(
                new ROSLIB.ServiceRequest({ topic }),
                (result: { publishers: string[] }) => { clearTimeout(timer); resolve(result.publishers); },
                (error: string) => { clearTimeout(timer); reject(new Error(error)); },
            );
        });
    }

    /** Node names currently in the graph, via `rosapi/nodes`. Bounded like getPublishers. */
    async getNodes(timeoutMs = 5000): Promise<string[]> {
        return new Promise((resolve, reject) => {
            if (!this.ros || this._connectionStatus !== 'connected') {
                reject(new Error('ROS bridge is not connected'));
                return;
            }
            const service = new ROSLIB.Service({
                ros: this.ros,
                name: '/rosapi/nodes',
                serviceType: 'rosapi/Nodes',
            });
            const timer = setTimeout(
                () => reject(new Error('rosapi/nodes did not respond — is the rosapi node running?')),
                timeoutMs,
            );
            service.callService(
                new ROSLIB.ServiceRequest({}),
                (result: { nodes: string[] }) => { clearTimeout(timer); resolve(result.nodes); },
                (error: string) => { clearTimeout(timer); reject(new Error(error)); },
            );
        });
    }

    /**
     * `persist` is per caller. `persist: false` keeps the URL out of localStorage: an
     * instance rosbridge is a transient choice, only a URL the user typed is remembered
     * across reloads. Reconnect loops (auto-connect tick, retry buttons) pass false too:
     * they only retry the current target and never choose a new default.
     */
    connect(url: string, options: { persist?: boolean } = {}): Promise<void> {
        if (this._connectionStatus !== 'disconnected') {
            return this.dial(url, options, ++this.connectGeneration);
        }
        // Auto-connect loops call connect(currentUrl) every second: a request for the
        // URL already being probed joins it instead of superseding it.
        const current = this.probing;
        if (current && current.url === url && current.generation === this.connectGeneration) {
            // A joiner keeps its own persist choice: it writes the URL once the shared
            // attempt succeeds, and a persist:false joiner never writes.
            if (options.persist ?? true) {
                return current.promise.then(() => { localStorage.setItem(ROS_URL_KEY, url); });
            }
            return current.promise;
        }
        const generation = ++this.connectGeneration;
        // The latest request is the target from now on, so currentUrl follows it
        // while the probe runs (only persisted once the dial starts).
        this.setUrl(url);
        const promise = this.dial(url, options, generation);
        const entry = { url, generation, promise };
        this.probing = entry;
        const clear = () => { if (this.probing === entry) this.probing = null; };
        promise.then(clear, clear);
        return promise;
    }

    private async dial(url: string, options: { persist?: boolean }, generation: number): Promise<void> {
        const persist = options.persist ?? true;
        if (this._connectionStatus === 'disconnected') {
            // Probes are per URL: a probe of another rosbridge must not answer for this one.
            let probe = this.pendingProbes.get(url);
            if (!probe) {
                probe = rosBridgeReachable(url).finally(() => { this.pendingProbes.delete(url); });
                this.pendingProbes.set(url, probe);
            }
            const reachable = await probe;
            // A newer connect() or a disconnect() ran while probing: this request is stale.
            if (generation !== this.connectGeneration) {
                throw new ConnectionCancelledError('Connection request superseded by a newer one');
            }
            if (!reachable) {
                Diagnostics.record('connection', 'socket', 'pending', 'waiting for the ROS bridge');
                throw new Error(describeRosBridgeFailure('not reachable yet', url));
            }
        }
        return new Promise((resolve, reject) => {
            logger(`Attempting to connect to ROS Bridge at ${url}...`);
            if (this._connectionStatus === 'connecting' || this._connectionStatus === 'connected') {
                if (this.url === url) {
                    resolve();
                    return;
                }
                // If connecting to a different URL, disconnect first
                this.disconnect();
            }

            this.setUrl(url);
            if (persist) localStorage.setItem(ROS_URL_KEY, url);
            Diagnostics.record('connection', 'url', 'ok', url);
            Diagnostics.record('connection', 'socket', 'pending', 'dialling...');

            if (this.ros) {
                this.ros.close();
                this.ros = null;
            }

            this.setConnectionStatus('connecting');
            this.startConnectionTimeout();

            try {
                this.ros = this.createConnection();

                const cleanup = () => {
                    this.ros?.off('connection', onConnect);
                    this.ros?.off('error', onError);
                    this.pendingConnectReject = null;
                };
                const onConnect = () => {
                    cleanup();
                    resolve();
                };
                const onError = (error: any) => {
                    cleanup();
                    reject(new Error(describeRosBridgeFailure(error, this.url)));
                };
                this.pendingConnectReject = (reason: Error) => {
                    cleanup();
                    reject(reason);
                };

                this.ros.on('connection', onConnect);
                this.ros.on('error', onError);
            } catch (error) {
                this.clearConnectionTimeout();
                this.setConnectionStatus('disconnected');
                this.pendingConnectReject = null;
                reject(error instanceof Error ? error : new Error(describeRosBridgeFailure(error, this.url)));
            }
        });
    }

    disconnect(): void {
        // Invalidate connects still probing, and settle one already dialling.
        this.connectGeneration++;
        this.clearConnectionTimeout();
        const rejectPending = this.pendingConnectReject;
        this.pendingConnectReject = null;
        if (this.ros) {
            this.ros.close();
            this.ros = null;
        }
        rejectPending?.(new ConnectionCancelledError());
        this.setConnectionStatus('disconnected');
    }
}

export {
    RosBridgeService
}
