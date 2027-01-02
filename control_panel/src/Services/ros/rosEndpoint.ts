/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export type OriginLocation = Pick<Location, 'protocol' | 'host'>;

function originUrl(path: string, location: OriginLocation): string {
    return `${location.protocol === 'https:' ? 'wss:' : 'ws:'}//${location.host}${path}`;
}

export function apiRosUrl(location: OriginLocation): string {
    return originUrl('/api/ros', location);
}

export function apiVideoUrl(topic: string, location: OriginLocation): string {
    return originUrl(`/api/stream/video?topic=${encodeURIComponent(topic)}`, location);
}

export function apiBasePath(rosUrl: string): string {
    return /\/api-port\/\d+(?=\/ros$)/.exec(rosUrl)?.[0] ?? '/api';
}

export function robotStreamUrl(rosUrl: string, location: OriginLocation): string {
    return originUrl(`${apiBasePath(rosUrl)}/robot/stream`, location);
}

export function apiWebRtcUrl(topic: string): string {
    return `/api/stream/webrtc?topic=${encodeURIComponent(topic)}`;
}
