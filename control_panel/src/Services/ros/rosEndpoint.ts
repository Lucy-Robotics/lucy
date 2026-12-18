/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { rosBridgeReachable } from './rosBridgeProbe.ts';

export type OriginLocation = Pick<Location, 'protocol' | 'host'>;

function originUrl(path: string, location: OriginLocation): string {
    return `${location.protocol === 'https:' ? 'wss:' : 'ws:'}//${location.host}${path}`;
}

export function apiRosUrl(location: OriginLocation): string {
    return originUrl('/api/ros', location);
}

export function rosbridgeUrl(location: OriginLocation): string {
    return originUrl('/rosbridge', location);
}

export function withoutLegacyOrigin(stored: string, location: OriginLocation): string {
    return stored === rosbridgeUrl(location) ? apiRosUrl(location) : stored;
}

export async function reachableUrl(
    url: string,
    location: OriginLocation,
    reachable: (url: string) => Promise<boolean> = rosBridgeReachable,
): Promise<string | null> {
    const candidates = url === apiRosUrl(location) ? [url, rosbridgeUrl(location)] : [url];
    for (const candidate of candidates) {
        if (await reachable(candidate)) return candidate;
    }
    return null;
}
