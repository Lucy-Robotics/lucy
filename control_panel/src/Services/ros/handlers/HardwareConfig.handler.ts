/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/**
 * ROS transport only: hardware YAML validation and URDF cross-checks run on the
 * `lucy_config_services` node (`config/get`, `config/save`). The frontend displays
 * returned `message` / `validation_errors` / `urdf_warnings` without rewriting backend text.
 */
/* eslint-disable @typescript-eslint/no-explicit-any */
import {
    HARDWARE_CONFIG_SERVICE_TYPES,
    hardwareConfigServiceUri,
    type HardwareConfigServiceSuffix,
} from '../../../Constants/hardwareConfigRos.ts';
import type {
    ActivateConfigResponse,
    DeleteConfigResponse,
    GetConfigResponse,
    ListConfigsResponse,
    SaveConfigResponse,
} from '../../../Constants/hardwareConfigTypes.ts';
import { callRosService, ServiceTimeoutError } from '../callRosService.ts';

const SERVICE_TIMEOUT_MS = 45_000;
const GET_TRY_MS = 5_000;

function callConfigService(
    suffix: HardwareConfigServiceSuffix,
    request: Record<string, unknown>,
    timeoutMs = SERVICE_TIMEOUT_MS,
) {
    return callRosService<unknown>(
        hardwareConfigServiceUri(suffix),
        HARDWARE_CONFIG_SERVICE_TYPES[suffix],
        request,
        { timeoutMs },
    );
}

function normalizeGetConfig(raw: any): GetConfigResponse {
    const success = Boolean(raw?.success);
    return {
        success,
        message: typeof raw?.message === 'string' ? raw.message : '',
        robot_package: typeof raw?.robot_package === 'string' ? raw.robot_package : '',
        config_name: typeof raw?.config_name === 'string' ? raw.config_name : '',
        config_yaml: typeof raw?.config_yaml === 'string' ? raw.config_yaml : '',
        flashed_config_name:
            typeof raw?.flashed_config_name === 'string' ? raw.flashed_config_name : '',
        flashed_at: typeof raw?.flashed_at === 'string' ? raw.flashed_at : '',
        actuator_models_yaml: typeof raw?.actuator_models_yaml === 'string' ? raw.actuator_models_yaml : '',
    };
}

function normalizeSaveConfig(raw: any): SaveConfigResponse {
    const validation_errors = Array.isArray(raw?.validation_errors)
        ? raw.validation_errors.filter((x: unknown) => typeof x === 'string')
        : [];
    const urdf_warnings = Array.isArray(raw?.urdf_warnings)
        ? raw.urdf_warnings.filter((x: unknown) => typeof x === 'string')
        : [];
    return {
        success: Boolean(raw?.success),
        message: typeof raw?.message === 'string' ? raw.message : '',
        validation_errors,
        urdf_warnings,
    };
}

function normalizeListConfigs(raw: any): ListConfigsResponse {
    const config_names = Array.isArray(raw?.config_names)
        ? raw.config_names.filter((x: unknown) => typeof x === 'string')
        : [];
    return {
        success: Boolean(raw?.success),
        message: typeof raw?.message === 'string' ? raw.message : '',
        active_config: typeof raw?.active_config === 'string' ? raw.active_config : '',
        config_names,
    };
}

function normalizeActivateConfig(raw: any): ActivateConfigResponse {
    return {
        success: Boolean(raw?.success),
        message: typeof raw?.message === 'string' ? raw.message : '',
        backup_name: typeof raw?.backup_name === 'string' ? raw.backup_name : '',
    };
}

function normalizeDeleteConfig(raw: any): DeleteConfigResponse {
    return {
        success: Boolean(raw?.success),
        message: typeof raw?.message === 'string' ? raw.message : '',
    };
}

/** A read sent before the config node is up is lost, so it is asked again. */
async function readConfig(request: Record<string, unknown>) {
    for (let left = SERVICE_TIMEOUT_MS - GET_TRY_MS; left > 0; left -= GET_TRY_MS) {
        try {
            return await callConfigService('get', request, GET_TRY_MS);
        } catch (error) {
            if (!(error instanceof ServiceTimeoutError)) throw error;
        }
    }
    return callConfigService('get', request, GET_TRY_MS);
}

export class HardwareConfigHandler {
    static async getConfig(configName: string): Promise<GetConfigResponse> {
        const raw = await readConfig({
            robot_package: '',
            config_name: configName,
        });
        return normalizeGetConfig(raw);
    }

    static async saveConfig(
        configName: string,
        configYaml: string,
        activate: boolean,
    ): Promise<SaveConfigResponse> {
        const raw = await callConfigService('save', {
            robot_package: '',
            config_name: configName,
            config_yaml: configYaml,
            activate,
        });
        return normalizeSaveConfig(raw);
    }

    static async listConfigs(): Promise<ListConfigsResponse> {
        const raw = await callConfigService('list', { robot_package: '' });
        return normalizeListConfigs(raw);
    }

    static async activateConfig(configName: string, robotPackage: string): Promise<ActivateConfigResponse> {
        const raw = await callConfigService('activate', {
            robot_package: robotPackage.trim(),
            config_name: configName,
        });
        return normalizeActivateConfig(raw);
    }

    static async deleteConfig(configName: string): Promise<DeleteConfigResponse> {
        const raw = await callConfigService('delete', {
            robot_package: '',
            config_name: configName,
        });
        return normalizeDeleteConfig(raw);
    }
}
