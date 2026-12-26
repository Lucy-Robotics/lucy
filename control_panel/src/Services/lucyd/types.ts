/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/**
 * Mirrors of lucyd-proto (apps/lucyd/crates/lucyd-proto/src/types.rs and
 * message.rs). Keep the wire names identical: lucyd serializes enums in
 * snake_case and tags replies/events/outer messages.
 */

export const PROTO_VERSION = 1;

export type UnitKind = 'service' | 'oneshot' | 'target' | 'timer';
export type ActiveState = 'inactive' | 'activating' | 'active' | 'deactivating' | 'failed';
export type JobKind = 'start' | 'stop' | 'restart';
export type DaemonPhase = 'loading' | 'running' | 'shutting_down';
export type Relation = 'requires' | 'wants';

export interface UnitSummary {
    name: string;
    module: string;
    kind: UnitKind;
    state: ActiveState;
    template: boolean;
    instance_of?: string;
    job?: JobKind;
    description?: string;
    unavailable?: string;
    tags?: string[];
    arg_module_type?: string;
}

export interface ModuleInfo {
    id: string;
    name?: string;
    module_type: string;
    path: string;
    units: UnitSummary[];
}

export interface Dependencies {
    requires: string[];
    wants: string[];
    after: string[];
    before: string[];
    required_by: string[];
    wanted_by: string[];
}

export interface TimerDetail {
    unit: string;
    on_active_ms?: number;
    on_unit_active_ms?: number;
    on_unit_inactive_ms?: number;
    next_unix_ms?: number;
}

export interface UnitDetail {
    summary: UnitSummary;
    exec: string[];
    cwd?: string;
    pid?: number;
    since_unix_ms?: number;
    exit_code?: number;
    reason?: string;
    timer?: TimerDetail;
    dependencies: Dependencies;
    logs: string[];
}

export interface DepNode {
    name: string;
    relation?: Relation;
    state: ActiveState;
    repeated: boolean;
    children: DepNode[];
}

/** A client request: `id` plus the flattened command, e.g. {"id":1,"cmd":"start","unit":"core.api"}. */
export type Command =
    | { cmd: 'hello'; proto: number }
    | { cmd: 'list' }
    | { cmd: 'get'; unit: string }
    | { cmd: 'tree'; unit: string }
    | { cmd: 'start'; unit: string; /** Instance argument (`%a`), e.g. the robot module id. */ arg?: string }
    | { cmd: 'stop'; unit: string }
    | { cmd: 'restart'; unit: string }
    | { cmd: 'reload' }
    | { cmd: 'subscribe' }
    /** Running instances with their argument and allocated ports (multi-robot). */
    | { cmd: 'instances' }
    | { cmd: 'shutdown' };

export type ClientRequest = { id: number } & Command;

export interface InstancePort {
    /** Declaring unit, e.g. `core.api@<instance>`. */
    unit: string;
    port: number;
}

export interface InstanceInfo {
    instance: string;
    arg?: string;
    /** Omitted by lucyd when the instance holds no port. */
    ports?: InstancePort[];
}

export type Reply =
    | { kind: 'hello'; daemon_version: string; proto: number; workspace: string; phase: DaemonPhase }
    | { kind: 'modules'; modules: ModuleInfo[] }
    | { kind: 'unit'; unit: UnitDetail }
    | { kind: 'tree'; root: DepNode }
    | { kind: 'instances'; instances: InstanceInfo[] }
    | { kind: 'done' };

export type LucydEvent =
    | { event: 'state'; unit: string; state: ActiveState; job?: JobKind; reason?: string }
    | { event: 'reloaded' }
    | { event: 'shutting_down' };

export type ServerMessage =
    | { type: 'response'; id: number; reply?: Reply; error?: string }
    | ({ type: 'event' } & LucydEvent);

export function parseServerMessage(text: string): ServerMessage {
    return JSON.parse(text) as ServerMessage;
}
