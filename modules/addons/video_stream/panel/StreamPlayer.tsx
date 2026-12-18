/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useState } from 'react';
import { JpegPlayer, type PlayerProps } from './JpegPlayer.tsx';
import { WebRtcPlayer } from './WebRtcPlayer.tsx';

export function StreamPlayer({ streamSource, ...shown }: PlayerProps) {
    const topic = streamSource?.topic;
    const [withoutWebRtc, setWithoutWebRtc] = useState<string | null>(null);
    const onUnavailable = useCallback(() => setWithoutWebRtc(topic ?? null), [topic]);

    if (!topic || withoutWebRtc === topic) return <JpegPlayer streamSource={streamSource} {...shown} />;
    return <WebRtcPlayer topic={topic} onUnavailable={onUnavailable} {...shown} />;
}
