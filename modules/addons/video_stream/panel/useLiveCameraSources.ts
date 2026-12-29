/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useMemo } from 'react';
import { installedSources, streamName, type StreamSource } from './streamSourcesFromHardwareYaml.ts';
import { useLucyModules } from '@panel/hooks/useLucyModules.ts';
import { useAvailableTopics } from './useAvailableTopics.ts';
import { useRosConnection } from '@panel/hooks/useRosConnection.hook.ts';
import { useStreamSources } from './useStreamSources.ts';
import { useTopicsOfType } from './useTopicsOfType.ts';

const COMPRESSED_IMAGE = 'sensor_msgs/msg/CompressedImage';

export interface LiveCameraSources {
    /** The cameras of the active hardware config, then the undeclared image streams that publish. */
    sources: StreamSource[];
    /** Declared cameras whose topic currently has a publisher: the only ones shown without the user choosing. */
    liveSources: StreamSource[];
    /** Topics with a live publisher, or `null` while availability is unknown. */
    availableTopics: Set<string> | null;
    /** Whether a stream can be shown at all — false only when we *know* nothing is publishing */
    hasLiveCamera: boolean;
}

/** Cameras of the active config, crossed with which ones actually publish. */
export function useLiveCameraSources(): LiveCameraSources {
    const { isConnected } = useRosConnection();
    const installed = useLucyModules(isConnected)?.installed;
    const configured = useStreamSources();
    const declared = useMemo(() => installedSources(configured, installed), [configured, installed]);
    const imageTopics = useTopicsOfType(COMPRESSED_IMAGE, isConnected);
    const undeclared = useMemo(() => imageTopics
        .filter((topic) => !configured.some((source) => source.topic === topic))
        .map((topic) => ({ id: topic, name: streamName(topic), topic, messageType: COMPRESSED_IMAGE })), [configured, imageTopics]);
    const topics = useMemo(() => [...declared, ...undeclared].map((s) => s.topic), [declared, undeclared]);
    const availableTopics = useAvailableTopics(topics, isConnected);

    return useMemo(() => {
        const sources = [...declared, ...undeclared.filter((s) => availableTopics?.has(s.topic))];
        const isLive = (s: StreamSource) => availableTopics === null || availableTopics.has(s.topic);
        return {
            sources,
            liveSources: declared.filter(isLive),
            availableTopics,
            hasLiveCamera: sources.some(isLive),
        };
    }, [declared, undeclared, availableTopics]);
}
