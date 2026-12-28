/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { startConfigurePipeline } from '../../Services/ros/handlers/ConfigurePipeline.handler.ts';
import { formatPipelineFailure } from './pipelineFailure.ts';

/** Regenerates, flashes and reloads every board from the active preset. */
export async function applyActivePreset(
    robotPackage: string,
    configName: string,
    onProgress?: (detail: string) => void,
): Promise<void> {
    const result = await startConfigurePipeline(
        {
            robot_package: robotPackage,
            mapping_file: configName,
            boards_to_flash: [],
            dry_run: false,
            build_only: false,
        },
        { onFeedback: (f) => onProgress?.(f.detail || f.phase) },
    ).promise;
    if (!result.success) throw new Error(formatPipelineFailure(result));
}
