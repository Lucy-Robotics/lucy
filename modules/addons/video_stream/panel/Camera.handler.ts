/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { apiVideoUrl } from "@panel/Services/ros/rosEndpoint.ts";
import { FrameRate } from "./frameRate.ts";
import type { StreamSource } from "./streamSourcesFromHardwareYaml.ts";

export const RECONNECT_MS = 1000;

type FrameListener = (imageData: Uint8Array, frameDelay?: number, fps?: number) => void;

export class CameraHandler {
    private static instance: CameraHandler | null = null;
    private socket: WebSocket | null = null;
    private reconnect: ReturnType<typeof setTimeout> | null = null;
    private subscribers: FrameListener[] = [];
    private frameRate = new FrameRate();
    private currentStreamSource: StreamSource | null = null;
    private hasEmptyDataWarning = false;
    private emptyDataWarningCallback: ((hasWarning: boolean) => void) | null = null;

    static getInstance(): CameraHandler {
        CameraHandler.instance ??= new CameraHandler();
        return CameraHandler.instance;
    }

    static cleanup(): void {
        CameraHandler.instance?.close();
        CameraHandler.instance = null;
    }

    private setEmptyDataWarning(hasWarning: boolean): void {
        if (this.hasEmptyDataWarning === hasWarning) return;
        this.hasEmptyDataWarning = hasWarning;
        this.emptyDataWarningCallback?.(hasWarning);
    }

    private open(): void {
        this.close();
        const source = this.currentStreamSource;
        if (!source || this.subscribers.length === 0) return;
        this.frameRate = new FrameRate();
        this.hasEmptyDataWarning = false;
        const socket = new WebSocket(apiVideoUrl(source.topic, window.location));
        socket.binaryType = 'arraybuffer';
        socket.onmessage = (event: MessageEvent) => {
            if (!(event.data instanceof ArrayBuffer)) return;
            socket.send('');
            this.receive(new Uint8Array(event.data));
        };
        socket.onclose = () => {
            if (this.socket !== socket) return;
            this.socket = null;
            this.reconnect = setTimeout(() => this.open(), RECONNECT_MS);
        };
        this.socket = socket;
    }

    private close(): void {
        if (this.reconnect) clearTimeout(this.reconnect);
        this.reconnect = null;
        const socket = this.socket;
        this.socket = null;
        socket?.close();
    }

    private receive(imageData: Uint8Array): void {
        const { delay, fps } = this.frameRate.tick(Date.now());
        this.setEmptyDataWarning(imageData.length === 0);
        if (imageData.length === 0) return;
        this.subscribers.forEach(sub => sub(imageData, delay, fps));
    }

    switchStreamSource(streamSource: StreamSource) {
        if (this.currentStreamSource?.id === streamSource.id) return;
        this.currentStreamSource = streamSource;
        this.open();
    }

    getCurrentStreamSource(): StreamSource | null {
        return this.currentStreamSource;
    }

    setEmptyDataWarningCallback(callback: (hasWarning: boolean) => void) {
        this.emptyDataWarningCallback = callback;
    }

    subscribeToCamera(callback: FrameListener, streamSource?: StreamSource) {
        this.subscribers.push(callback);
        if (streamSource && streamSource.id !== this.currentStreamSource?.id) {
            this.switchStreamSource(streamSource);
        } else if (!this.socket && !this.reconnect) {
            this.open();
        }
    }

    unsubscribeFromCamera(callback: FrameListener) {
        this.subscribers = this.subscribers.filter(sub => sub !== callback);
        if (this.subscribers.length === 0) this.close();
    }
}
