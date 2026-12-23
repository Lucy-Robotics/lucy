/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useMemo } from 'react';
import type { StreamSource } from './streamSourcesFromHardwareYaml.ts';
import { useAvailableTopics } from './useAvailableTopics.ts';
import { useRosConnection } from '@panel/hooks/useRosConnection.hook.ts';
import { useStreamSources } from './useStreamSources.ts';
import { useTopicsOfType } from './useTopicsOfType.ts';

const COMPRESSED_IMAGE = 'sensor_msgs/msg/CompressedImage';

export interface LiveCameraSources {
    /** The cameras of the active hardware config, then the undeclared image streams that publish. */
    sources: StreamSource[];
    /** Cameras whose topic currently has a publisher. */
    liveSources: StreamSource[];
    /** Topics with a live publisher, or `null` while availability is unknown. */
    availableTopics: Set<string> | null;
    /** Whether a stream can be shown at all — false only when we *know* nothing is publishing */
    hasLiveCamera: boolean;
}

/** Cameras of the active config, crossed with which ones actually publish. */
export function useLiveCameraSources(): LiveCameraSources {
    const declared = useStreamSources();
    const { isConnected } = useRosConnection();
    const imageTopics = useTopicsOfType(COMPRESSED_IMAGE, isConnected);
    const undeclared = useMemo(() => imageTopics
        .filter((topic) => !declared.some((source) => source.topic === topic))
        .map((topic) => ({ id: topic, name: topic, topic, messageType: COMPRESSED_IMAGE })), [declared, imageTopics]);
    const topics = useMemo(() => [...declared, ...undeclared].map((s) => s.topic), [declared, undeclared]);
    const availableTopics = useAvailableTopics(topics, isConnected);

    return useMemo(() => {
        const sources = [...declared, ...undeclared.filter((s) => availableTopics?.has(s.topic))];
        const liveSources = availableTopics === null
            ? sources
            : sources.filter((s) => availableTopics.has(s.topic));
        return {
            sources,
            liveSources,
            availableTopics,
            hasLiveCamera: liveSources.length > 0,
        };
    }, [declared, undeclared, availableTopics]);
}
