/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { act } from './react-harness.ts';
import type { ActiveState, ClientRequest, InstanceInfo, JobKind, Reply, UnitDetail } from '../src/Services/lucyd/types.ts';
import { INSTANCE_API_PORT, instanceUnit, lucydModules } from './fixtures/backendReplies.ts';

/** Like lucyd, names the instance of a bare template after its first argument. */
function startedUnit({ unit, args = [] }: { unit: string; args?: string[] }): string {
    return unit.endsWith('@') ? `${unit}${args[0]}` : unit;
}

export function fakeLucyd(backends: string[]) {
    const modules = lucydModules(backends);
    const lucy = modules[0];
    const sent: ClientRequest[] = [];
    const sockets: FakeSocket[] = [];
    let instances: InstanceInfo[] = [];
    let isSilent = false;
    const refusals: Partial<Record<ClientRequest['cmd'], string>> = {};
    const details: Record<string, Pick<UnitDetail, 'logs' | 'reason'>> = {};

    const allUnits = () => modules.flatMap(({ units }) => units);

    /** Like lucyd, stops what the target started; no event tells it yet, only the next list. */
    const stopFollowers = (target: string) => {
        const instance = target.split('@')[1];
        for (const unit of allUnits()) {
            const isUp = unit.state === 'active' || unit.state === 'activating';
            if (instance && unit.name !== target && unit.name.endsWith(`@${instance}`) && isUp) unit.job = 'stop';
        }
    };

    const replyTo = (request: ClientRequest): Reply => {
        if (request.cmd === 'hello') return { kind: 'hello', daemon_version: '0', proto: request.proto, workspace: '/w', phase: 'running' };
        if (request.cmd === 'list') return structuredClone({ kind: 'modules', modules });
        if (request.cmd === 'instances') return { kind: 'instances', instances };
        if (request.cmd === 'stop') stopFollowers(request.unit);
        if (request.cmd === 'start') return { kind: 'started', unit: startedUnit(request) };
        if (request.cmd === 'get') return { kind: 'unit', unit: { summary: { state: 'inactive' }, logs: [], ...details[request.unit] } as unknown as UnitDetail };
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
            if (isSilent) return;
            const refusal = refusals[request.cmd];
            const answer = refusal ? { error: refusal } : { reply: replyTo(request) };
            queueMicrotask(() => this.onmessage?.({ data: JSON.stringify({ type: 'response', id: request.id, ...answer }) }));
        }
        close() {
            this.readyState = 3;
            this.onclose?.();
        }
    }

    const globals = globalThis as unknown as { WebSocket: unknown };
    const previous = globals.WebSocket;
    globals.WebSocket = FakeSocket;

    return {
        commands: () => sent.filter(({ cmd }) => cmd === 'start' || cmd === 'stop')
            .map((request) => `${request.cmd} ${startedUnit(request as { unit: string; args?: string[] })}`),
        isAskedToShutDown: () => sent.some(({ cmd }) => cmd === 'shutdown'),
        printed: (unit: string, logs: string[], reason?: string) => { details[unit] = { logs, reason }; },
        install: (addon: string) => { modules.push({ id: addon, module_type: 'addon', path: `modules/addons/${addon}`, units: [] }); },
        keepSilent: () => { isSilent = true; },
        refuse: (cmd: ClientRequest['cmd'], reason: string) => { refusals[cmd] = reason; },
        refuseRobot: (template: string, robot: string) => {
            lucy.units.find(({ name }) => name === template)!.args![0].refused = [robot];
        },
        tag: (template: string, tags: string[]) => {
            lucy.units.find(({ name }) => name === template)!.tags = tags;
        },
        setAvailable: (template: string, isAvailable: boolean) => act(async () => {
            lucy.units.find(({ name }) => name === template)!.unavailable = isAvailable ? undefined : 'not installed';
            for (const socket of sockets) socket.onmessage?.({ data: JSON.stringify({ type: 'event', event: 'reloaded' }) });
        }),
        setUnit: (name: string, state: ActiveState, job?: JobKind) => act(async () => {
            const [, instance] = name.split('@');
            const owner = modules.find(({ id }) => name.startsWith(`${id}.`)) ?? lucy;
            const unit = allUnits().find((entry) => entry.name === name);
            if (unit) Object.assign(unit, { state, job });
            else owner.units.push(instanceUnit(name, state, job));
            const others = instances.filter((entry) => entry.instance !== instance);
            instances = state === 'inactive' && !job
                ? others
                : [...others, { instance, args: [instance], ports: [{ unit: `core.api@${instance}`, port: INSTANCE_API_PORT }] }];
            for (const socket of sockets) socket.onmessage?.({ data: JSON.stringify({ type: 'event', event: 'state', unit: name, state, job }) });
        }),
        shutDown: () => act(async () => {
            for (const socket of sockets.splice(0)) {
                socket.onmessage?.({ data: JSON.stringify({ type: 'event', event: 'shutting_down' }) });
                socket.close();
            }
        }),
        restore: () => { globals.WebSocket = previous; },
    };
}
