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
import type { WorkflowStepSlice } from '../activateWorkflowStepTypes.ts';
import { readableError } from '../calibration/calibrationModel.ts';
import type { HardwareDoc } from './boardsModel.ts';
import { advanceTo, applyFeedback, failSteps, finishSteps, initialBoardSteps, type BoardApplyMode } from './boardWorkflow.ts';
import { withAutoSerial } from './detectedBoards.ts';

export type ApplyMode = BoardApplyMode;
export type ApplyStage ='idle' | 'saving' | 'activating' | 'building' | 'done' | 'failed';

export interface BoardsEditor {
    doc: HardwareDoc | null;
    appliedDoc: HardwareDoc | null;
    configName: string;
    loadError: string;
    dirty: boolean;
    stage: ApplyStage;
    detail: string;
    steps: WorkflowStepSlice[];
    edit: (next: HardwareDoc) => void;
    reload: () => void;
    apply: (boardId: string, mode: ApplyMode) => Promise<void>;
}

export function useBoardsEditor(): BoardsEditor {
    const { isConnected } = useRosConnection();
    const [doc, setDoc] = useState<HardwareDoc | null>(null);
    const [appliedDoc, setAppliedDoc] = useState<HardwareDoc | null>(null);
    const [configName, setConfigName] = useState('');
    const [robotPackage, setRobotPackage] = useState('');
    const [loadError, setLoadError] = useState('');
    const [dirty, setDirty] = useState(false);
    const [stage, setStage] = useState<ApplyStage>('idle');
    const [detail, setDetail] = useState('');
    const [steps, setSteps] = useState<WorkflowStepSlice[]>([]);
    const [loadCount, setLoadCount] = useState(0);

    useEffect(() => {
        if (!isConnected) return;
        HardwareConfigHandler.getConfig('')
            .then((config) => {
                if (!config.success) throw new Error(config.message || 'Could not read the active config.');
                const loaded = parseHardwareConfigYaml(config.config_yaml) as HardwareDoc;
                setDoc(loaded);
                setAppliedDoc(loaded);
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
                setSteps(failSteps);
                setStage('failed');
                setDetail(message);
            };
            try {
                setSteps(advanceTo(initialBoardSteps(mode), 'validate'));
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
                setSteps((previous) => advanceTo(previous, 'activate'));
                setStage('activating');
                setDetail('Activating the config');
                const activated = await HardwareConfigHandler.activateConfig(configName, robotPackage);
                if (!activated.success) return fail(activated.message || 'Could not activate the config.');
                setDirty(false);
                if (mode === 'save') {
                    setSteps(finishSteps);
                    setStage('done');
                    setDetail('Saved and activated. Build or flash to apply it to the board.');
                    return;
                }
                setSteps((previous) => advanceTo(previous, 'generate'));
                setStage('building');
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
                            setSteps((previous) => applyFeedback(previous, feedback));
                            setDetail(`${feedback.phase}: ${feedback.detail}`);
                        },
                    },
                ).promise;
                if (!result.success) {
                    return fail(result.errors.map(readableError).join('\n') || result.message);
                }
                setAppliedDoc(prepared);
                setSteps(finishSteps);
                setStage('done');
                setDetail(result.boards_flashed.length > 0 ? `Flashed ${result.boards_flashed.join(', ')}` : result.message);
            } catch (error) {
                fail((error as Error).message);
            }
        },
        [doc, configName, robotPackage],
    );

    return { doc, appliedDoc, configName, loadError, dirty, stage, detail, steps, edit, reload, apply };
}
