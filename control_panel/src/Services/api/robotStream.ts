/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { decodeJointFrame, encodeJointFrame } from './jointFrame.ts';
import { withClientId } from '../../Utils/clientIdentity.ts';

export type ControlReply = { active_client: string; refused: string };
export type DelegationReply = { delegate: string; refused: string };
type ServerText = { client_id?: unknown; active_client?: unknown; delegate?: unknown; refused?: unknown };

export class RobotStream {
    private static instance: RobotStream | null = null;
    private socket: WebSocket | null = null;
    private url = '';
    private pendingReplies: ((reply: ServerText | null) => void)[] = [];
    private jointOrder: string[] = [];
    private loadingJointOrder = false;
    private latestPositions = new Map<string, number>();
    private _clientId = '';
    private seq = 0;

    static getInstance(): RobotStream {
        RobotStream.instance ??= new RobotStream();
        return RobotStream.instance;
    }

    get clientId(): string {
        return this._clientId;
    }

    get isOpen(): boolean {
        return this._clientId !== '' && this.socket?.readyState === WebSocket.OPEN;
    }

    get basePath(): string {
        return new URL(this.url).pathname.replace(/\/robot\/stream$/, '');
    }

    connect(url: string) {
        if (this.socket && this.url === url) return;
        const previous = this.socket;
        this.reset();
        previous?.close();
        this.url = url;
        const socket = new WebSocket(withClientId(url));
        socket.binaryType = 'arraybuffer';
        socket.onmessage = (event: MessageEvent) => {
            if (this.socket === socket) this.receive(event.data);
        };
        socket.onclose = () => {
            if (this.socket === socket) this.reset();
        };
        this.socket = socket;
    }

    async requestControl(acquire: boolean): Promise<ControlReply | null> {
        const reply = await this.ask(acquire ? 'acquire' : 'release');
        return reply && { active_client: text(reply.active_client), refused: text(reply.refused) };
    }

    async delegate(name: string | null): Promise<DelegationReply | null> {
        const reply = await this.ask(name ? `delegate ${name}` : 'undelegate');
        return reply && { delegate: text(reply.delegate), refused: text(reply.refused) };
    }

    private ask(command: string): Promise<ServerText | null> {
        if (!this.isOpen) return Promise.resolve(null);
        this.socket?.send(command);
        return new Promise((resolve) => this.pendingReplies.push(resolve));
    }

    sendTarget(positions: ReadonlyMap<string, number>, durationMs: number): boolean {
        if (!this.isOpen || this.jointOrder.length === 0) return false;
        const joints = this.jointOrder.map((name) => positions.get(name) ?? this.latestPositions.get(name));
        if (!joints.every((joint): joint is number => joint !== undefined && Number.isFinite(joint))) return false;
        this.seq = (this.seq + 1) >>> 0;
        const tUs = Math.round(performance.now() * 1000);
        this.socket?.send(encodeJointFrame({ seq: this.seq, tUs, durationMs, joints }));
        return true;
    }

    private receive(data: unknown) {
        if (typeof data === 'string') {
            this.receiveText(data);
            return;
        }
        const frame = data instanceof ArrayBuffer ? decodeJointFrame(data) : null;
        if (!frame) return;
        if (frame.joints.length !== this.jointOrder.length) {
            void this.loadJointOrder();
            return;
        }
        frame.joints.forEach((position, i) => this.latestPositions.set(this.jointOrder[i], position));
    }

    private receiveText(text: string) {
        let message: ServerText;
        try {
            message = JSON.parse(text) as ServerText;
        } catch {
            return;
        }
        if (typeof message.client_id === 'string') {
            this._clientId = message.client_id;
            void this.loadJointOrder();
        } else {
            this.pendingReplies.shift()?.(message);
        }
    }

    private async loadJointOrder() {
        if (this.loadingJointOrder) return;
        this.loadingJointOrder = true;
        const socket = this.socket;
        let order: string[] | null = null;
        try {
            const response = await fetch(`${this.basePath}/robot/joints`);
            if (response.ok) order = (await response.json()) as string[];
        } catch {
            order = [];
        }
        if (this.socket !== socket) return;
        if (order) this.jointOrder = order;
        this.loadingJointOrder = false;
    }

    private reset() {
        this.socket = null;
        this.loadingJointOrder = false;
        this._clientId = '';
        this.jointOrder = [];
        this.latestPositions.clear();
        this.pendingReplies.splice(0).forEach((resolve) => resolve(null));
    }

    static cleanup() {
        RobotStream.instance?.socket?.close();
        RobotStream.instance = null;
    }
}

function text(value: unknown): string {
    return typeof value === 'string' ? value : '';
}
