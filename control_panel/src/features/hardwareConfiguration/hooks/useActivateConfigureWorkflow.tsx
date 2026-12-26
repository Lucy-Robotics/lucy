/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { MessageInstance } from 'antd/es/message/interface';
import { useCallback, useRef, useState } from 'react';
import type { ConfigurePipelineFeedbackNormalized } from '../../../Constants/hardwareConfigTypes.ts';
import { HardwareConfigHandler } from '../../../Services/ros/handlers/HardwareConfig.handler.ts';
import { startConfigurePipeline } from '../../../Services/ros/handlers/ConfigurePipeline.handler.ts';
import { pipelineSkipDetail, stepMarkers } from '../pipelineSkip.ts';
import type {
    WorkflowStepId,
    WorkflowStepSlice,
} from '../activateWorkflowStepTypes.ts';

function initialSteps(
    simulationOnly: boolean,
    buildOnly: boolean,
    activateOnly: boolean,
): WorkflowStepSlice[] {
    const skippedBuildFlash = simulationOnly
        ? [
            {
                id: 'build' as const,
                title: 'BUILD',
                status: 'skipped' as const,
                fraction: 0,
                detail: 'Skipped (simulation only)',
            },
            {
                id: 'flash' as const,
                title: 'FLASH',
                status: 'skipped' as const,
                fraction: 0,
                detail: 'Skipped (simulation only)',
            },
        ]
        : [];

    if (simulationOnly) {
        return [
            { id: 'validate', title: 'VALIDATE', status: 'pending', fraction: 0, detail: '' },
            { id: 'activate', title: 'ACTIVATE', status: 'pending', fraction: 0, detail: '' },
            {
                id: 'generate',
                title: 'GENERATE',
                status: 'pending',
                fraction: 0,
                detail: 'ros2_control + controllers',
            },
            { id: 'reload', title: 'RELOAD', status: 'pending', fraction: 0, detail: '' },
            ...skippedBuildFlash,
        ];
    }

    return [
        { id: 'validate', title: 'VALIDATE', status: 'pending', fraction: 0, detail: '' },
        { id: 'activate', title: 'ACTIVATE', status: 'pending', fraction: 0, detail: '' },
        {
            id: 'generate',
            title: 'GENERATE',
            status: activateOnly ? 'skipped' : 'pending',
            fraction: 0,
            detail: activateOnly
                ? 'Skipped (activate only)'
                : 'ros2_control + controllers (before firmware build)',
        },
        {
            id: 'build',
            title: 'BUILD',
            status: activateOnly ? 'skipped' : 'pending',
            fraction: 0,
            detail: activateOnly ? 'Skipped (activate only)' : 'Firmware only',
        },
        {
            id: 'flash',
            title: 'FLASH',
            status: buildOnly || activateOnly ? 'skipped' : 'pending',
            fraction: 0,
            detail: buildOnly
                ? 'Skipped (build only)'
                : activateOnly
                    ? 'Skipped (activate only)'
                    : '',
        },
        {
            id: 'reload',
            title: 'RELOAD',
            status: activateOnly ? 'skipped' : 'pending',
            fraction: 0,
            detail: activateOnly ? 'Skipped (activate only)' : '',
        },
    ];
}

export function computeWorkflowOverallPercent(steps: WorkflowStepSlice[]): number {
    const applicable = steps.filter((s) => s.status !== 'skipped');
    if (applicable.length === 0) return 0;
    const w = 1 / applicable.length;
    let sum = 0;
    for (const s of applicable) {
        if (s.status === 'done') sum += w;
        else if (s.status === 'running') {
            sum += w * Math.max(0, Math.min(1, s.fraction));
            break;
        } else break;
    }
    return Math.round(sum * 100);
}

function fractionForValidateDryRun(f: ConfigurePipelineFeedbackNormalized): number {
    const p = f.phase?.toLowerCase() ?? '';
    if (p === 'validate') return Math.max(0, Math.min(1, f.progress * 0.55));
    if (p === 'generate') return Math.max(0, Math.min(1, 0.45 + f.progress * 0.55));
    return Math.max(0, Math.min(1, f.progress));
}

function fractionForGeneratePhase(f: ConfigurePipelineFeedbackNormalized): number {
    const p = f.phase?.toLowerCase() ?? '';
    if (p === 'generate') return Math.max(0, Math.min(1, f.progress));
    return 0;
}

function fractionForBuildPhase(f: ConfigurePipelineFeedbackNormalized): number {
    const p = f.phase?.toLowerCase() ?? '';
    if (p === 'build') return Math.max(0, Math.min(1, f.progress));
    return 0;
}

export interface UseActivateConfigureWorkflowParams {
    messageApi: MessageInstance;
    isConnected: boolean;
    robotPackageName: string;
    refetchActiveHardware: () => Promise<unknown>;
}

export function useActivateConfigureWorkflow({
    messageApi,
    isConnected,
    robotPackageName,
    refetchActiveHardware,
}: UseActivateConfigureWorkflowParams) {
    const [workflowRunning, setWorkflowRunning] = useState(false);
    const [steps, setSteps] = useState<WorkflowStepSlice[]>(() => initialSteps(false, false, false));
    const [lastRunSucceeded, setLastRunSucceeded] = useState(false);
    const abortRef = useRef<(() => void) | null>(null);
    const runIdRef = useRef(0);

    const workflowOverallPercent = computeWorkflowOverallPercent(steps);

    const abortWorkflow = useCallback(() => {
        abortRef.current?.();
        abortRef.current = null;
    }, []);

    const resetWorkflowPresentation = useCallback(
        (simulationOnly: boolean, buildOnly: boolean, activateOnly: boolean) => {
            setSteps(initialSteps(simulationOnly, buildOnly, activateOnly));
            setLastRunSucceeded(false);
        },
        [],
    );

    const patchStep = useCallback((id: WorkflowStepId, patch: Partial<Omit<WorkflowStepSlice, 'id' | 'title'>>) => {
        setSteps((prev) => prev.map((s) => (s.id === id ? { ...s, ...patch } : s)));
    }, []);

    const runActivateWorkflow = useCallback(
        async (params: {
            targetConfigName: string;
            boardsToFlash: string[];
            buildOnly: boolean;
            activateOnly: boolean;
            simulationOnly: boolean;
            refreshSavedConfigs: () => Promise<unknown>;
        }) => {
            const {
                targetConfigName,
                boardsToFlash,
                buildOnly,
                activateOnly,
                simulationOnly,
            } = params;
            const rp = robotPackageName.trim();
            if (!isConnected) {
                messageApi.error('Connect to ROS bridge first.');
                return;
            }
            if (!targetConfigName.trim()) {
                messageApi.warning('Pick a TARGET configuration.');
                return;
            }
            if (!rp) {
                messageApi.error('Robot package is not known yet — wait for config/get.');
                return;
            }

            const runId = ++runIdRef.current;
            abortRef.current = null;
            setWorkflowRunning(true);
            setLastRunSucceeded(false);
            setSteps(initialSteps(simulationOnly, buildOnly, activateOnly));

            const shouldContinue = () => runId === runIdRef.current;

            const failStep = (id: WorkflowStepId, msg: string) => {
                if (!shouldContinue()) return;
                patchStep(id, { status: 'error', fraction: 1, detail: msg });
                // Toast keeps a short headline; full text is on the step card.
                const toast = msg.split('\n')[0]?.slice(0, 180) || msg;
                messageApi.error(toast);
            };

            const formatPipelineFailure = (res: {
                message?: string;
                errors?: string[];
            }): string => {
                const bits: string[] = [];
                const push = (raw: string) => {
                    const t = raw.trim();
                    if (!t) return;
                    if (t.startsWith('{')) {
                        try {
                            const j = JSON.parse(t) as { message?: string };
                            if (typeof j.message === 'string' && j.message.trim()) {
                                bits.push(j.message.trim());
                                return;
                            }
                        } catch {
                            /* keep raw */
                        }
                    }
                    bits.push(t);
                };
                if (res.message) push(res.message);
                for (const e of res.errors ?? []) push(e);
                const unique: string[] = [];
                for (const b of bits) {
                    if (!unique.includes(b)) unique.push(b);
                }
                return unique.join('\n') || 'Configure pipeline failed';
            };

            try {
                patchStep('validate', { status: 'running', fraction: 0, detail: 'Dry run…' });

                const dry = startConfigurePipeline(
                    {
                        robot_package: rp,
                        mapping_file: targetConfigName.trim(),
                        boards_to_flash: boardsToFlash,
                        dry_run: true,
                        build_only: false,
                        simulation_only: simulationOnly,
                    },
                    {
                        onFeedback: (f) => {
                            if (!shouldContinue()) return;
                            patchStep('validate', {
                                status: 'running',
                                fraction: fractionForValidateDryRun(f),
                                detail: f.detail || f.phase,
                            });
                        },
                    },
                );
                abortRef.current = dry.abort;

                const dryRes = await dry.promise;
                abortRef.current = null;
                if (!shouldContinue()) return;

                if (!dryRes.success) {
                    failStep('validate', formatPipelineFailure(dryRes));
                    return;
                }
                patchStep('validate', { status: 'done', fraction: 1, detail: 'OK' });

                patchStep('activate', { status: 'running', fraction: 0.5, detail: '/config/activate…' });

                const act = await HardwareConfigHandler.activateConfig(targetConfigName.trim(), rp);
                if (!shouldContinue()) return;
                if (!act.success) {
                    failStep('activate', act.message || 'Activate failed');
                    return;
                }
                const backup = act.backup_name?.trim();
                patchStep('activate', {
                    status: 'done',
                    fraction: 1,
                    detail: backup ? `Backup: ${backup}` : 'OK',
                });
                await params.refreshSavedConfigs();
                await refetchActiveHardware();

                if (activateOnly && !simulationOnly) {
                    patchStep('generate', {
                        status: 'skipped',
                        fraction: 0,
                        detail: 'Skipped (activate only)',
                    });
                    patchStep('build', {
                        status: 'skipped',
                        fraction: 0,
                        detail: 'Skipped (activate only)',
                    });
                    patchStep('flash', {
                        status: 'skipped',
                        fraction: 0,
                        detail: 'Skipped (activate only)',
                    });
                    patchStep('reload', {
                        status: 'skipped',
                        fraction: 0,
                        detail: 'Skipped (activate only)',
                    });
                    await refetchActiveHardware();
                    messageApi.success('Configuration activated (generate, build, flash, and reload skipped).');
                    setLastRunSucceeded(true);
                    return;
                }

                patchStep('generate', { status: 'running', fraction: 0, detail: '' });
                if (!simulationOnly) {
                    patchStep('build', { status: 'pending', fraction: 0, detail: '' });
                    if (!buildOnly) {
                        patchStep('flash', { status: 'pending', fraction: 0, detail: '' });
                    }
                }
                patchStep('reload', { status: 'pending', fraction: 0, detail: '' });

                let sawGenerate = false;
                let sawBuild = false;
                let sawFlash = false;
                let sawReload = false;
                const { markDone, markSkipped } = stepMarkers(patchStep);
                const wet = startConfigurePipeline(
                    {
                        robot_package: rp,
                        mapping_file: '',
                        boards_to_flash: boardsToFlash,
                        dry_run: false,
                        build_only: buildOnly,
                        simulation_only: simulationOnly,
                    },
                    {
                        onFeedback: (f: ConfigurePipelineFeedbackNormalized) => {
                            if (!shouldContinue()) return;
                            const phase = (f.phase || '').toLowerCase();

                            if (phase === 'reload') {
                                sawReload = true;
                                patchStep('generate', { status: 'done', fraction: 1, detail: 'OK' });
                                if (!simulationOnly) {
                                    markDone('build');
                                    if (buildOnly) {
                                        patchStep('flash', {
                                            status: 'skipped',
                                            fraction: 0,
                                            detail: 'Skipped (build only)',
                                        });
                                    } else {
                                        markDone('flash');
                                    }
                                }
                                patchStep('reload', {
                                    status: 'running',
                                    fraction: Math.max(0, Math.min(1, f.progress)),
                                    detail: f.detail || phase,
                                });
                            } else if (phase === 'flash') {
                                sawFlash = true;
                                patchStep('generate', { status: 'done', fraction: 1, detail: 'OK' });
                                markDone('build');
                                const flashSkip = pipelineSkipDetail(f.detail);
                                if (flashSkip) {
                                    markSkipped('flash', flashSkip);
                                    return;
                                }
                                patchStep('flash', {
                                    status: 'running',
                                    fraction: Math.max(0, Math.min(1, f.progress)),
                                    detail: f.detail || phase,
                                });
                            } else if (phase === 'build') {
                                sawBuild = true;
                                patchStep('generate', { status: 'done', fraction: 1, detail: 'OK' });
                                const buildSkip = pipelineSkipDetail(f.detail);
                                if (buildSkip) {
                                    markSkipped('build', buildSkip);
                                    return;
                                }
                                patchStep('build', {
                                    status: 'running',
                                    fraction: fractionForBuildPhase(f),
                                    detail: f.detail || phase,
                                });
                            } else if (phase === 'generate') {
                                sawGenerate = true;
                                patchStep('generate', {
                                    status: 'running',
                                    fraction: fractionForGeneratePhase(f),
                                    detail: f.detail || phase,
                                });
                            }
                        },
                    },
                );
                abortRef.current = wet.abort;

                const wetRes = await wet.promise;
                abortRef.current = null;
                if (!shouldContinue()) return;

                if (!wetRes.success) {
                    const msg = formatPipelineFailure(wetRes);
                    if (simulationOnly) {
                        if (sawReload) failStep('reload', msg);
                        else failStep('generate', msg);
                    } else if (sawReload) {
                        failStep('reload', msg);
                    } else if (sawFlash) {
                        failStep('flash', msg);
                    } else if (sawBuild) {
                        failStep('build', msg);
                    } else if (sawGenerate) {
                        failStep('generate', msg);
                    } else {
                        failStep('generate', msg);
                    }
                    return;
                }

                patchStep('generate', { status: 'done', fraction: 1, detail: 'OK' });
                if (!simulationOnly) {
                    markDone('build');
                    if (buildOnly) {
                        patchStep('flash', {
                            status: 'skipped',
                            fraction: 0,
                            detail: 'Skipped (build only)',
                        });
                    } else {
                        markDone('flash');
                    }
                }
                patchStep('reload', { status: 'done', fraction: 1, detail: 'OK' });
                await refetchActiveHardware();
                messageApi.success(`Workflow finished: ${wetRes.message || 'OK'}`);
                setLastRunSucceeded(true);
            } catch (e) {
                if (!shouldContinue()) return;
                const msg = e instanceof Error ? e.message : 'Workflow failed';
                messageApi.error(msg);
                setSteps((prev) =>
                    prev.map((s) =>
                        s.status === 'running' ? { ...s, status: 'error', detail: msg, fraction: s.fraction } : s,
                    ),
                );
            } finally {
                abortRef.current = null;
                if (runId === runIdRef.current) setWorkflowRunning(false);
            }
        },
        [
            isConnected,
            messageApi,
            patchStep,
            refetchActiveHardware,
            robotPackageName,
        ],
    );

    return {
        workflowRunning,
        workflowSteps: steps,
        workflowOverallPercent,
        workflowLastRunSucceeded: lastRunSucceeded,
        runActivateWorkflow,
        abortWorkflow,
        resetWorkflowPresentation,
    };
}
