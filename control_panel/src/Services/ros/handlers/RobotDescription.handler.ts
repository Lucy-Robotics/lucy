/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { RosService } from '../ros.service.ts';
import { Diagnostics } from '../../diagnostics.service.ts';
import { fetchRobotDescription } from '../../api/description.ts';
import { RobotStream } from '../../api/robotStream.ts';

/** First retry delay; doubles up to FETCH_MAX_DELAY_MS. */
const FETCH_DELAY_MS = 2000;
const FETCH_MAX_DELAY_MS = 15000;

type Listener = (urdf: string | null) => void;

export class RobotDescriptionHandler {
    private static _instance: RobotDescriptionHandler | null = null;

    private unsubscribeStatus: () => void;
    private unsubscribeDescription: () => void;
    private unsubscribeClose: () => void;
    private latestFetch = 0;
    private listeners: Set<Listener> = new Set();
    private _urdf: string | null = null;
    private retryTimer: ReturnType<typeof setTimeout> | null = null;
    private retryDelay: number = FETCH_DELAY_MS;

    private constructor() {
        this.unsubscribeStatus = RosService.getInstance().onStatusChange((status) => {
            if (status === 'connected') {
                this.resubscribe();
            } else if (status === 'disconnected') {
                this.latestFetch++;
                this.cancelRetry();
                this.setUrdf(null);
            }
        });
        this.unsubscribeDescription = RobotStream.getInstance().onDescription(() => this.resubscribe());
        this.unsubscribeClose = RobotStream.getInstance().onClose(() => {
            if (RosService.getInstance().isConnected && this.retryTimer === null) this.scheduleRetry();
        });
    }

    static getInstance(): RobotDescriptionHandler {
        if (!RobotDescriptionHandler._instance) {
            RobotDescriptionHandler._instance = new RobotDescriptionHandler();
        }
        return RobotDescriptionHandler._instance;
    }

    get urdf(): string | null {
        return this._urdf;
    }

    /** Register `cb`, immediately invoked with the current value (may be null). */
    subscribe(cb: Listener): () => void {
        this.listeners.add(cb);
        cb(this._urdf);
        return () => {
            this.listeners.delete(cb);
        };
    }

    /** Fetch now rather than waiting out the backoff (the Retry button). */
    resubscribe() {
        this.cancelRetry();
        this.retryDelay = FETCH_DELAY_MS;
        void this.fetchUrdf();
    }

    private setUrdf(v: string | null) {
        if (v === this._urdf) return;
        this._urdf = v;
        Diagnostics.record(
            'connection', 'description',
            v ? 'ok' : 'pending',
            v ? `${v.length} bytes of URDF` : 'not received',
        );
        this.listeners.forEach((cb) => cb(v));
    }

    private cancelRetry() {
        if (this.retryTimer !== null) {
            clearTimeout(this.retryTimer);
            this.retryTimer = null;
        }
    }

    private scheduleRetry() {
        this.cancelRetry();
        const delay = this.retryDelay;
        this.retryDelay = Math.min(this.retryDelay * 2, FETCH_MAX_DELAY_MS);
        this.retryTimer = setTimeout(() => {
            this.retryTimer = null;
            void this.fetchUrdf();
        }, delay);
    }

    private async fetchUrdf(): Promise<void> {
        const fetchId = ++this.latestFetch;
        RobotStream.getInstance().reopen();
        const urdf = await fetchRobotDescription();
        if (fetchId !== this.latestFetch) return;
        if (urdf) this.setUrdf(urdf);
        else this.scheduleRetry();
    }

    static cleanup() {
        if (RobotDescriptionHandler._instance) {
            RobotDescriptionHandler._instance.cancelRetry();
            RobotDescriptionHandler._instance.unsubscribeDescription();
            RobotDescriptionHandler._instance.unsubscribeClose();
            RobotDescriptionHandler._instance.unsubscribeStatus();
            RobotDescriptionHandler._instance = null;
        }
    }
}
