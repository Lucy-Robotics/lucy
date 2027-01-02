/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { HardwareConfigHandler } from '../../../Services/ros/handlers/HardwareConfig.handler.ts';

export type SavedCalibrations = { robot: string; arms: Record<string, string> };

type ConfigReader = Pick<typeof HardwareConfigHandler, 'listConfigs' | 'getConfig'>;

export async function readSavedCalibrations(configs: ConfigReader = HardwareConfigHandler): Promise<SavedCalibrations> {
    const { config_names: names } = await configs.listConfigs();
    const presets = await Promise.all(names.map((name) => configs.getConfig(name)));
    const unread = presets.find((preset) => !preset.success);
    if (unread) throw new Error(unread.message);
    const calibrated = presets.filter((preset) => /^calibration:/m.test(preset.config_yaml));
    return {
        robot: calibrated[0]?.robot_package ?? '',
        arms: Object.fromEntries(calibrated.map((preset) => [preset.config_name, preset.config_yaml])),
    };
}

export function calibrationsFile(saved: SavedCalibrations): string {
    return JSON.stringify({ lucy_calibrations: 1, ...saved }, null, 2);
}
