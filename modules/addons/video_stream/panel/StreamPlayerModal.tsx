/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useMemo, useState } from 'react';
import { Select, Tooltip } from 'antd';
import { StreamPlayer } from "./StreamPlayer.tsx";
import { StreamMetrics } from "./StreamMetrics.tsx";
import { FloatingViewerModal } from './FloatingViewerModal.tsx';
import { useLiveCameraSources } from './useLiveCameraSources.ts';
import { useCameraFrameSize } from './useCameraFrameSize.ts';
import type { StreamSource } from './streamSourcesFromHardwareYaml.ts';
import {
    UI_WARNING,
    UI_BORDER_MUTED,
    UI_CHROME_SURFACE,
    UI_INPUT_SURFACE,
    UI_TEXT_SECONDARY_MUTED,
} from '@panel/Constants/uiTheme.ts';

const WARNING_BADGE_STYLE: React.CSSProperties = {
    color: UI_WARNING,
    fontFamily: 'monospace',
    fontSize: 10,
    padding: '2px 6px',
    backgroundColor: UI_INPUT_SURFACE,
    border: `1px solid ${UI_WARNING}`,
    borderRadius: 0,
};

const SELECT_POPUP_STYLE = {
    popup: {
        root: {
            backgroundColor: UI_CHROME_SURFACE,
            borderColor: UI_BORDER_MUTED,
        }
    }
};

interface StreamPlayerModalProps {
    isVisible: boolean;
    onClose: () => void;
    initialPosition?: { x: number; y: number };
    initialSize?: { w: number; h: number };
}

const NO_CAMERA = 'no-camera';

export function StreamPlayerModal({
    isVisible,
    onClose,
    initialPosition = { x: 100, y: 100 },
    initialSize = { w: 600, h: 340 },
}: StreamPlayerModalProps) {
    const [frameDelay, setFrameDelay] = useState<number>(0);
    const [fps, setFps] = useState<number>(0);
    const [selectedSourceId, setSelectedSourceId] = useState<string | null>(null);
    const [hasEmptyDataWarning, setHasEmptyDataWarning] = useState<boolean>(false);
    const [aspectRatio, setAspectRatio] = useState<number | null>(null);
    const { sources, availableTopics, liveSources } = useLiveCameraSources();

    const isAvailable = useCallback(
        (source: StreamSource) => availableTopics === null || availableTopics.has(source.topic),
        [availableTopics],
    );

    const selectedSource = sources.find((s) => s.id === selectedSourceId) ?? null;
    const activeSource = selectedSourceId === NO_CAMERA
        ? null
        : selectedSource && isAvailable(selectedSource)
            ? selectedSource
            : liveSources[0] ?? null;
    const frameSize = useCameraFrameSize(activeSource?.topic);

    const handleStreamSourceChange = (value: string) => {
        setSelectedSourceId(value);
        setHasEmptyDataWarning(false);
    };

    const selectOptions = useMemo(
        () => [
            { value: NO_CAMERA, label: 'No camera', disabled: false },
            ...sources.map((source) => {
                const available = isAvailable(source);
                return {
                    value: source.id,
                    label: available ? source.name : `${source.name} (unavailable)`,
                    disabled: !available,
                };
            }),
        ],
        [sources, isAvailable],
    );

    return (
        <FloatingViewerModal
            modalName="STREAM"
            headerExtra={
                <>
                    <Tooltip title="Select the camera stream to display">
                        <Select
                            size="small"
                            value={activeSource?.id ?? NO_CAMERA}
                            onChange={handleStreamSourceChange}
                            style={{ width: 150 }}
                            options={selectOptions}
                            disabled={sources.length === 0}
                            popupMatchSelectWidth={false}
                            styles={SELECT_POPUP_STYLE}
                        />
                    </Tooltip>
                    <Tooltip
                        title={frameSize.offered
                            ? 'Camera resolution, shared by every screen and recording'
                            : 'This camera offers no resolution choice'}
                    >
                        <Select
                            size="small"
                            aria-label="Camera resolution"
                            value={frameSize.value}
                            placeholder="RESOLUTION"
                            onChange={frameSize.change}
                            style={{ width: 125 }}
                            options={frameSize.options}
                            disabled={!frameSize.offered}
                            popupMatchSelectWidth={false}
                            styles={SELECT_POPUP_STYLE}
                        />
                    </Tooltip>
                    <StreamMetrics fps={fps} frameDelay={frameDelay} />
                    {hasEmptyDataWarning && (
                        <span
                            style={WARNING_BADGE_STYLE}
                            title="Topic is not publishing compressed image data. Check ROS configuration."
                        >
                            ⚠️ NO DATA
                        </span>
                    )}
                </>
            }
            isVisible={isVisible}
            onClose={onClose}
            initialPosition={initialPosition}
            initialSize={initialSize}
            contentAspectRatio={aspectRatio}
        >
            {frameSize.error && (
                <span style={{ ...WARNING_BADGE_STYLE, position: 'absolute', left: 8, bottom: 8, zIndex: 1 }}>
                    ⚠️ {frameSize.error}
                </span>
            )}
            {activeSource ? (
                <StreamPlayer
                    onFrameDelayChange={setFrameDelay}
                    onFpsChange={setFps}
                    streamSource={activeSource}
                    onEmptyDataWarning={setHasEmptyDataWarning}
                    onAspectRatioChange={setAspectRatio}
                />
            ) : (
                <div
                    style={{
                        width: '100%',
                        height: '100%',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        color: UI_TEXT_SECONDARY_MUTED,
                        fontFamily: 'monospace',
                        fontSize: 12,
                        textAlign: 'center',
                        padding: 12,
                    }}
                >
                    {sources.length > 0 ? 'NO CAMERA' : 'NO CAMERA IN THE ACTIVE HARDWARE CONFIGURATION'}
                </div>
            )}
        </FloatingViewerModal>
    );
}
