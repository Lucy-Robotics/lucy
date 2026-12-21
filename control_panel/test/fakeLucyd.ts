/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act } from './react-harness.ts';
import type { ActiveState, ClientRequest, InstanceInfo, JobKind, ModuleInfo, Reply, UnitSummary } from '../src/Services/lucyd/types.ts';

const template = (name: string): UnitSummary => (
    { name, module: 'lucy', kind: 'target', state: 'inactive', template: true, tags: ['robot'], arg_module_type: 'robot' }
);

export function fakeLucyd(backends: string[]) {
    const lucy: ModuleInfo = { id: 'lucy', module_type: 'core', path: 'modules/lucy', units: backends.map((id) => template(`lucy.${id}@`)) };
    const robots: ModuleInfo[] = ['inmoov_urdf', 'marty_urdf'].map((id) => ({ id, module_type: 'robot', path: `modules/robots/${id}`, units: [] }));
    const panel: ModuleInfo = {
        id: 'control_panel', module_type: 'panel', path: 'control_panel',
        units: [
            { name: 'control_panel.dev', module: 'control_panel', kind: 'service', state: 'active', template: false, tags: ['tools'] },
            { name: 'control_panel.session', module: 'control_panel', kind: 'target', state: 'active', template: false },
        ],
    };
    const installed: ModuleInfo[] = [['emulator', 'backend'], ['gazebo', 'backend'], ['poses', 'addon']]
        .map(([id, module_type]) => ({ id, module_type, path: `modules/${id}`, units: [] }));
    const sent: ClientRequest[] = [];
    const sockets: FakeSocket[] = [];
    let instances: InstanceInfo[] = [];
    let refusal: string | null = null;

    const replyTo = (request: ClientRequest): Reply => {
        if (request.cmd === 'hello') return { kind: 'hello', daemon_version: '0', proto: request.proto, workspace: '/w', phase: 'running' };
        if (request.cmd === 'list') return structuredClone({ kind: 'modules', modules: [lucy, panel, ...robots, ...installed] });
        if (request.cmd === 'instances') return { kind: 'instances', instances };
        return { kind: 'done' };
    };

    class FakeSocket {
        static CONNECTING = 0;
        static OPEN = 1;
        readyState = 1;
        onopen: (() => void) | null = null;
        onclose: (() => void) | null = null;
        onmessage: ((event: { data: string }) => void) | null = null;
        constructor() { sockets.push(this); }
        send(text: string) {
            const request = JSON.parse(text) as ClientRequest;
            sent.push(request);
            const answer = request.cmd === 'start' && refusal ? { error: refusal } : { reply: replyTo(request) };
            queueMicrotask(() => this.onmessage?.({ data: JSON.stringify({ type: 'response', id: request.id, ...answer }) }));
        }
        close() { this.readyState = 3; }
    }

    const globals = globalThis as unknown as { WebSocket: unknown };
    const previous = globals.WebSocket;
    globals.WebSocket = FakeSocket;

    return {
        commands: () => sent.filter(({ cmd }) => cmd === 'start' || cmd === 'stop')
            .map((request) => `${request.cmd} ${(request as { unit: string }).unit}`),
        refuseStarts: (reason: string) => { refusal = reason; },
        setUnit: (name: string, state: ActiveState, job?: JobKind) => act(async () => {
            const [owner, instance] = name.split('@');
            const unit = lucy.units.find((entry) => entry.name === name);
            if (unit) Object.assign(unit, { state, job });
            else lucy.units.push({ name, module: 'lucy', kind: 'target', state, job, template: false, instance_of: `${owner}@`, tags: ['robot'] });
            instances = state === 'inactive' && !job
                ? instances.filter((entry) => entry.instance !== instance)
                : [{ instance, arg: instance, ports: [{ unit: `core.api@${instance}`, port: 21000 }] }];
            for (const socket of sockets) socket.onmessage?.({ data: JSON.stringify({ type: 'event', event: 'state', unit: name, state, job }) });
        }),
        restore: () => { globals.WebSocket = previous; },
    };
}
