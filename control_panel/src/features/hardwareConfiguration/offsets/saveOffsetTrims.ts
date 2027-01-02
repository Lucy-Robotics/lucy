/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { HardwareConfigHandler } from '../../../Services/ros/handlers/HardwareConfig.handler.ts';
import { parseHardwareConfigYaml, stringifyHardwareConfigYaml } from '../../../Utils/hardwareConfigYaml.ts';
import { trimJointOffsets, type Corrections, type TrimmedActuator } from './offsetTrimModel.ts';

export interface SaveTrimsRequest {
    corrections: Corrections;
    runningOffsets: Map<string, number>;
    onProgress: (detail: string) => void;
}

export interface SavedTrims {
    configName: string;
    trimmed: TrimmedActuator[];
}

export async function saveOffsetTrims(request: SaveTrimsRequest): Promise<SavedTrims> {
    const { corrections, runningOffsets, onProgress } = request;
    onProgress('Reading the active preset…');
    const active = await HardwareConfigHandler.getConfig('');
    if (!active.success) throw new Error(active.message || 'Could not read the active preset.');
    const configName = active.config_name.trim();
    if (!configName) throw new Error('No preset is active.');

    const { doc, trimmed } = trimJointOffsets(
        parseHardwareConfigYaml(active.config_yaml),
        corrections,
        runningOffsets,
    );

    onProgress(`Saving ${configName}…`);
    const saved = await HardwareConfigHandler.saveConfig(
        configName,
        stringifyHardwareConfigYaml(doc),
        true,
    );
    if (!saved.success) {
        throw new Error([saved.message, ...saved.validation_errors].filter(Boolean).join(' '));
    }
    return { configName, trimmed };
}
