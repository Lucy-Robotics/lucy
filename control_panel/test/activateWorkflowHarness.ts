/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act, renderHook } from './react-harness.ts';
import ROSLIB from 'roslib';

type FakeCall = { op: string; id: string; service?: string; args?: { dry_run?: boolean; build_only?: boolean; mapping_file?: string } };
type BridgeMessage = Record<string, unknown>;
export type PipelineRun = (id: string) => BridgeMessage[];

const { RosService } = await import('../src/Services/ros/ros.service.ts');
const { useActivateConfigureWorkflow } = await import('../src/features/hardwareConfiguration/hooks/useActivateConfigureWorkflow.tsx');

export const feedback = (id: string, phase: string, detail = '', progress = 0.5) =>
    ({ op: 'action_feedback', id, values: { phase, progress, detail } });

export const result = (id: string, values: Record<string, unknown> = {}, status = 4) => ({
    op: 'action_result',
    id,
    status,
    result: true,
    values: { success: true, message: '', config_name: 'default', boards_flashed: [], errors: [], ...values },
});

const succeeds: PipelineRun = (id) => [result(id)];

export async function activateWorkflowHarness() {
    const bridge = {
        dryRun: succeeds,
        wetRun: succeeds,
        sent: [] as FakeCall[],
        messages: [] as string[],
        refetches: 0,
    };
    const fakeRos = new ROSLIB.Ros({});
    const socket = { onmessage: null as ((event: { data: string }) => void) | null };
    Object.assign(fakeRos, { socket });
    const deliver = (msg: BridgeMessage) => socket.onmessage?.({ data: JSON.stringify(msg) });
    fakeRos.callOnConnection = (call: FakeCall) => {
        bridge.sent.push(call);
        queueMicrotask(() => {
            if (call.op === 'call_service') {
                fakeRos.emit(call.id, { result: true, values: { success: true, message: '', config_yaml: '', config_name: 'default' } });
            } else if (call.op === 'send_action_goal') {
                (call.args?.dry_run ? bridge.dryRun : bridge.wetRun)(call.id).forEach(deliver);
            }
        });
    };
    const service = RosService.getInstance();
    service.ros = fakeRos;
    (service as unknown as { setConnectionStatus(status: string): void }).setConnectionStatus('connected');

    const messageApi = {
        error: (m: string) => bridge.messages.push(m),
        warning: (m: string) => bridge.messages.push(m),
        success: () => {},
        info: () => {},
    };
    const workflow = await renderHook(() => useActivateConfigureWorkflow({
        messageApi: messageApi as never,
        isConnected: true,
        robotPackageName: 'so_arm101_urdf',
        refetchActiveHardware: async () => { bridge.refetches += 1; },
    }), undefined);

    const current = () => workflow.result.current;
    return Object.assign(bridge, {
        current,
        unmount: workflow.unmount,
        step: (id: string) => current().workflowSteps.find((s) => s.id === id),
        run: (options: { buildOnly?: boolean; simulationOnly?: boolean; boardsToFlash?: string[]; refreshSavedConfigs?: () => Promise<void> } = {}) =>
            act(() => current().runActivateWorkflow({
                targetConfigName: 'default',
                boardsToFlash: ['rp2040_left_arm'],
                buildOnly: false,
                activateOnly: false,
                simulationOnly: false,
                refreshSavedConfigs: async () => {},
                ...options,
            })),
    });
}
