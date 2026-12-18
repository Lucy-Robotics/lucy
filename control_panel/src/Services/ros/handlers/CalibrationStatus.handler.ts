/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { CalibrationStatus } from '../../../features/hardwareConfiguration/calibration/calibrationModel.ts';
import { RosBridgeService, type ConnectionStatus } from '../ros.service.ts';
import { CalibrationHandler } from './Calibration.handler.ts';

const STATUS_TIMEOUT_MS = 5000;

export interface CalibrationStatusSnapshot {
    status: CalibrationStatus | null;
    timedOut: boolean;
}

const UNKNOWN: CalibrationStatusSnapshot = { status: null, timedOut: false };
const SILENT: CalibrationStatusSnapshot = { status: null, timedOut: true };

export class CalibrationStatusHandler {
    private static _instance: CalibrationStatusHandler | null = null;

    private snapshot = UNKNOWN;
    private listeners = new Set<() => void>();
    private timer: ReturnType<typeof setTimeout> | null = null;

    private constructor() {
        const rosService = RosBridgeService.getInstance();
        rosService.onStatusChange((status) => this.onConnection(status));
        CalibrationHandler.subscribeStatus((status) => this.publish(status));
        this.onConnection(rosService.connectionStatus);
    }

    static getInstance(): CalibrationStatusHandler {
        if (!CalibrationStatusHandler._instance) {
            CalibrationStatusHandler._instance = new CalibrationStatusHandler();
        }
        return CalibrationStatusHandler._instance;
    }

    readonly current = (): CalibrationStatusSnapshot => this.snapshot;

    readonly subscribe = (listener: () => void): (() => void) => {
        this.listeners.add(listener);
        return () => {
            this.listeners.delete(listener);
        };
    };

    publish(status: CalibrationStatus) {
        this.stopTimer();
        this.set({ status, timedOut: false });
    }

    private onConnection(connection: ConnectionStatus) {
        this.stopTimer();
        this.set(UNKNOWN);
        if (connection === 'connected') {
            this.timer = setTimeout(() => {
                this.timer = null;
                this.set(SILENT);
            }, STATUS_TIMEOUT_MS);
        }
    }

    private stopTimer() {
        if (this.timer) clearTimeout(this.timer);
        this.timer = null;
    }

    private set(next: CalibrationStatusSnapshot) {
        if (next === this.snapshot) return;
        this.snapshot = next;
        this.listeners.forEach((listener) => listener());
    }
}
