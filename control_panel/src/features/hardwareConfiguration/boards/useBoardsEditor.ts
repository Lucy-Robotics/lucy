/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useState } from 'react';
import { useRosConnection } from '../../../hooks/useRosConnection.hook.ts';
import { startConfigurePipeline } from '../../../Services/ros/handlers/ConfigurePipeline.handler.ts';
import { HardwareConfigHandler } from '../../../Services/ros/handlers/HardwareConfig.handler.ts';
import {
    parseHardwareConfigYaml,
    stringifyHardwareConfigYaml,
} from '../../../Utils/hardwareConfigYaml.ts';
import { readableError } from '../calibration/calibrationModel.ts';
import type { HardwareDoc } from './boardsModel.ts';
import { withAutoSerial } from './detectedBoards.ts';

export type ApplyMode = 'save' | 'build' | 'flash';
export type ApplyStage ='idle' | 'saving' | 'activating' | 'building' | 'done' | 'failed';

export interface BoardsEditor {
    doc: HardwareDoc | null;
    configName: string;
    loadError: string;
    dirty: boolean;
    stage: ApplyStage;
    detail: string;
    progress: number;
    edit: (next: HardwareDoc) => void;
    reload: () => void;
    apply: (boardId: string, mode: ApplyMode) => Promise<void>;
}

export function useBoardsEditor(): BoardsEditor {
    const { isConnected } = useRosConnection();
    const [doc, setDoc] = useState<HardwareDoc | null>(null);
    const [configName, setConfigName] = useState('');
    const [robotPackage, setRobotPackage] = useState('');
    const [loadError, setLoadError] = useState('');
    const [dirty, setDirty] = useState(false);
    const [stage, setStage] = useState<ApplyStage>('idle');
    const [detail, setDetail] = useState('');
    const [progress, setProgress] = useState(0);
    const [loadCount, setLoadCount] = useState(0);

    useEffect(() => {
        if (!isConnected) return;
        HardwareConfigHandler.getConfig('')
            .then((config) => {
                if (!config.success) throw new Error(config.message || 'Could not read the active config.');
                setDoc(parseHardwareConfigYaml(config.config_yaml) as HardwareDoc);
                setConfigName(config.config_name);
                setRobotPackage(config.robot_package);
                setLoadError('');
                setDirty(false);
            })
            .catch((error: Error) => setLoadError(error.message));
    }, [isConnected, loadCount]);

    const edit = useCallback((next: HardwareDoc) => {
        setDoc(next);
        setDirty(true);
        setStage('idle');
    }, []);

    const reload = useCallback(() => setLoadCount((count) => count + 1), []);

    const apply = useCallback(
        async (boardId: string, mode: ApplyMode) => {
            if (!doc) return;
            const fail = (message: string) => {
                setStage('failed');
                setDetail(message);
            };
            try {
                setStage('saving');
                setDetail('Validating and saving the config');
                const prepared = withAutoSerial(doc, boardId);
                setDoc(prepared);
                const saved = await HardwareConfigHandler.saveConfig(
                    configName,
                    stringifyHardwareConfigYaml(prepared),
                    false,
                );
                if (!saved.success) {
                    return fail([saved.message, ...saved.validation_errors].filter(Boolean).join('\n'));
                }
                setStage('activating');
                setDetail('Activating the config');
                const activated = await HardwareConfigHandler.activateConfig(configName, robotPackage);
                if (!activated.success) return fail(activated.message || 'Could not activate the config.');
                setDirty(false);
                if (mode === 'save') {
                    setStage('done');
                    setDetail('Saved and activated. Build or flash to apply it to the board.');
                    return;
                }
                setStage('building');
                setProgress(0);
                setDetail(mode === 'flash' ? `Building and flashing ${boardId}` : `Building ${boardId}`);
                const result = await startConfigurePipeline(
                    {
                        robot_package: robotPackage,
                        mapping_file: '',
                        boards_to_flash: [boardId],
                        dry_run: false,
                        build_only: mode === 'build',
                    },
                    {
                        onFeedback: (feedback) => {
                            setProgress(feedback.progress);
                            setDetail(`${feedback.phase}: ${feedback.detail}`);
                        },
                    },
                ).promise;
                if (!result.success) {
                    return fail(result.errors.map(readableError).join('\n') || result.message);
                }
                setStage('done');
                setDetail(result.boards_flashed.length > 0 ? `Flashed ${result.boards_flashed.join(', ')}` : result.message);
            } catch (error) {
                fail((error as Error).message);
            }
        },
        [doc, configName, robotPackage],
    );

    return { doc, configName, loadError, dirty, stage, detail, progress, edit, reload, apply };
}
