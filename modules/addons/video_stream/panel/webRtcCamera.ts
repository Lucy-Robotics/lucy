/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { apiWebRtcUrl } from '@panel/Services/ros/rosEndpoint.ts';

export const CONNECT_TIMEOUT_MS = 5000;
export const REOPEN_MS = 1000;

interface Listener {
    onVideo: (video: MediaStream) => void;
    onUnavailable: () => void;
}

export class WebRtcCamera {
    private peer: RTCPeerConnection | null = null;
    private timer: ReturnType<typeof setTimeout> | null = null;
    private worked = false;
    private closed = false;

    constructor(private readonly topic: string, private readonly listener: Listener) {
        void this.open();
    }

    close(): void {
        this.closed = true;
        this.drop();
    }

    private async open(): Promise<void> {
        if (typeof RTCPeerConnection === 'undefined') {
            this.listener.onUnavailable();
            return;
        }
        const peer = new RTCPeerConnection();
        this.peer = peer;
        this.timer = setTimeout(() => this.lost(peer), CONNECT_TIMEOUT_MS);
        const { receiver } = peer.addTransceiver('video', { direction: 'recvonly' });
        if ('jitterBufferTarget' in receiver) receiver.jitterBufferTarget = 0;
        peer.ontrack = (event) => {
            if (this.peer === peer) this.listener.onVideo(new MediaStream([event.track]));
        };
        peer.onconnectionstatechange = () => {
            if (peer.connectionState === 'connected') this.connected(peer);
            else if (['failed', 'disconnected', 'closed'].includes(peer.connectionState)) this.lost(peer);
        };
        try {
            await peer.setLocalDescription(await peer.createOffer());
            const reply = await fetch(apiWebRtcUrl(this.topic), {
                method: 'POST',
                body: peer.localDescription?.sdp,
                signal: AbortSignal.timeout(CONNECT_TIMEOUT_MS),
            });
            if (!reply.ok) {
                this.refused(peer);
                return;
            }
            await peer.setRemoteDescription({ type: 'answer', sdp: await reply.text() });
        } catch {
            this.lost(peer);
        }
    }

    private connected(peer: RTCPeerConnection): void {
        if (this.peer !== peer) return;
        this.worked = true;
        if (this.timer) clearTimeout(this.timer);
        this.timer = null;
    }

    private lost(peer: RTCPeerConnection): void {
        if (this.closed || this.peer !== peer) return;
        this.drop();
        if (this.worked) this.timer = setTimeout(() => void this.open(), REOPEN_MS);
        else this.listener.onUnavailable();
    }

    private refused(peer: RTCPeerConnection): void {
        if (this.closed || this.peer !== peer) return;
        this.drop();
        this.listener.onUnavailable();
    }

    private drop(): void {
        if (this.timer) clearTimeout(this.timer);
        this.timer = null;
        const peer = this.peer;
        this.peer = null;
        peer?.close();
    }
}
