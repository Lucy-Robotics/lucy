/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef } from 'react';
import { FrameRate } from './frameRate.ts';
import type { PlayerProps } from './JpegPlayer.tsx';
import { WebRtcCamera } from './webRtcCamera.ts';

interface WebRtcPlayerProps extends Omit<PlayerProps, 'streamSource'> {
    topic: string;
    onUnavailable: () => void;
}

export function WebRtcPlayer({ topic, onUnavailable, onFrameDelayChange, onFpsChange, onEmptyDataWarning, onAspectRatioChange }: WebRtcPlayerProps) {
    const videoRef = useRef<HTMLVideoElement>(null);

    useEffect(() => {
        const video = videoRef.current;
        if (!video) return;
        const frameRate = new FrameRate();
        let nextFrame = 0;
        const measure = () => {
            const { delay, fps } = frameRate.tick(Date.now());
            onFrameDelayChange?.(delay);
            onFpsChange?.(fps);
            nextFrame = video.requestVideoFrameCallback(measure);
        };
        if ('requestVideoFrameCallback' in video) nextFrame = video.requestVideoFrameCallback(measure);
        onEmptyDataWarning?.(false);
        const camera = new WebRtcCamera(topic, {
            onVideo: (stream) => { video.srcObject = stream; },
            onUnavailable,
        });
        return () => {
            camera.close();
            if (nextFrame) video.cancelVideoFrameCallback(nextFrame);
            video.srcObject = null;
        };
    }, [topic, onUnavailable, onFrameDelayChange, onFpsChange, onEmptyDataWarning]);

    return (
        <video
            ref={videoRef}
            autoPlay
            muted
            playsInline
            onLoadedMetadata={({ currentTarget: video }) => onAspectRatioChange?.(video.videoWidth / video.videoHeight)}
            style={{ width: '100%', height: '100%', objectFit: 'contain' }}
        />
    );
}
