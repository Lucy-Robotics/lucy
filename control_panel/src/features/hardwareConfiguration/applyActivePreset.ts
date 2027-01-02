/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { startConfigurePipeline } from '../../Services/ros/handlers/ConfigurePipeline.handler.ts';
import { HardwareConfigHandler } from '../../Services/ros/handlers/HardwareConfig.handler.ts';
import { formatPipelineFailure } from './pipelineFailure.ts';

export async function activateAndApplyPreset(
    robotPackage: string,
    configName: string,
    onProgress?: (detail: string) => void,
): Promise<void> {
    const done = await HardwareConfigHandler.activateConfig(configName, robotPackage);
    if (!done.success) throw new Error(done.message || 'Could not activate the preset.');
    await applyActivePreset(robotPackage, configName, onProgress);
}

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
