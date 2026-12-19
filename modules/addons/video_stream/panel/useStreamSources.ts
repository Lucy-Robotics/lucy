/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useMemo } from 'react';
import type { StreamSource } from './streamSourcesFromHardwareYaml.ts';
import { useActiveHardwareRos } from '@panel/contexts/ActiveHardwareRosContext';
import { streamSourcesFromHardwareYaml } from './streamSourcesFromHardwareYaml.ts';

/** Stream picker entries: cameras declared by the active hardware config. */
export function useStreamSources(): StreamSource[] {
    const { activeHardwareDoc, activeHardwareFetchEpoch } = useActiveHardwareRos();

    return useMemo(() => {
        return activeHardwareDoc ? streamSourcesFromHardwareYaml(activeHardwareDoc) : [];
        // activeHardwareFetchEpoch: rebuild when pipeline activates a new preset.
    }, [activeHardwareDoc, activeHardwareFetchEpoch]);
}
