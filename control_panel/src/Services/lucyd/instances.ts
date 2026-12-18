/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { LucydClient } from './client.ts';
import type { ActiveState, InstanceInfo, JobKind, ModuleInfo, UnitSummary } from './types.ts';

const ROBOT_TAG = 'robot';

/** A whole-robot target found in the module list, e.g. `lucy.emulator@`. */
export interface RobotTemplate {
    module: string;
    /** Full template name including the trailing @, e.g. `lucy.emulator@`. */
    template: string;
}

function isRobotTagged(unit: UnitSummary): boolean {
    return unit.tags?.includes(ROBOT_TAG) ?? false;
}

function isLive(unit: UnitSummary): boolean {
    return unit.job !== undefined || (unit.state !== 'inactive' && unit.state !== 'failed');
}

/** The available `robot`-tagged templates that take a robot module, from a lucyd `list` reply. */
export function robotTemplates(modules: ModuleInfo[]): RobotTemplate[] {
    const templates: RobotTemplate[] = [];
    for (const module of modules) {
        for (const unit of module.units) {
            if (unit.template && isRobotTagged(unit) && unit.arg_module_type === 'robot' && !unit.unavailable) {
                templates.push({ module: module.id, template: unit.name });
            }
        }
    }
    return templates.sort((a, b) => a.template.localeCompare(b.template));
}

/** Installed robot modules (module_type == "robot"), e.g. `so_arm101_urdf`. */
export function robotModules(modules: ModuleInfo[]): string[] {
    return modules
        .filter((module) => module.module_type === 'robot')
        .map((module) => module.id)
        .sort();
}

/**
 * The rosbridge port allocated to `instance`: the port of its
 * `core.rosbridge@<instance>` unit, or undefined when the instance has none.
 */
export function rosbridgePort(instances: InstanceInfo[], instance: string): number | undefined {
    const info = instances.find((entry) => entry.instance === instance);
    const port = info?.ports?.find((entry) => entry.unit.endsWith(`.rosbridge@${instance}`));
    return port?.port;
}

/** Range lucyd allocates instance ports from; the dev proxy refuses anything else. */
export const INSTANCE_PORT_RANGE = { min: 21000, max: 21999 } as const;

/**
 * WebSocket URL of an instance's rosbridge, through the panel's own origin
 * (`/rosbridge-port/<port>`, proxied by Vite to 127.0.0.1:<port>). A direct
 * `ws://host:port` would need every instance port reachable from the browser and
 * would be blocked as mixed content on an https panel. Serving the same path in
 * production is a reverse-proxy concern, outside this change.
 */
export function rosbridgeWsUrl(port: number, origin?: { protocol: string; host: string }): string {
    const where = origin ?? (typeof window === 'undefined' ? { protocol: 'http:', host: '127.0.0.1' } : window.location);
    return `${where.protocol === 'https:' ? 'wss:' : 'ws:'}//${where.host}/rosbridge-port/${port}`;
}

/**
 * The template of the unit that launched `instance`, so Stop takes the whole
 * instance down: its live `robot`-tagged target (`lucy.hardware@arm` ->
 * `lucy.hardware@`), else its live robot module target, else any live `*.robot@`.
 */
export function robotTemplateOf(modules: ModuleInfo[], instance: string): string | undefined {
    const suffix = `@${instance}`;
    const live = modules.flatMap((module) =>
        module.units
            .filter((unit) => unit.name.endsWith(suffix) && isLive(unit))
            .map((unit) => ({ unit, moduleType: module.module_type })),
    );
    const robotTarget = ({ unit }: { unit: UnitSummary }) => unit.name.endsWith(`.robot${suffix}`);
    const root =
        live.find(({ unit }) => isRobotTagged(unit)) ??
        live.find((entry) => robotTarget(entry) && entry.moduleType === 'robot') ??
        live.find(robotTarget);
    return root?.unit.name.slice(0, root.unit.name.length - instance.length);
}

export interface InstanceUnit {
    name: string;
    state: ActiveState;
    job?: JobKind;
}

/** Where an instance's units stand, as the control page's start-up screen shows it. */
export interface InstanceStack {
    units: InstanceUnit[];
    /** The `*.robot@<instance>` target is active and nothing of the instance is still starting or stopping. */
    ready: boolean;
    /** Units that failed: a target stays active when a `wants` member fails, so they must be shown. */
    failed: string[];
}

/** The concrete units of `instance` (`<module>.<unit>@<instance>`) and whether the robot is up. */
export function instanceStack(modules: ModuleInfo[], instance: string): InstanceStack {
    const suffix = `@${instance}`;
    const units: InstanceUnit[] = [];
    for (const module of modules) {
        for (const unit of module.units) {
            if (!unit.template && unit.name.endsWith(suffix)) {
                units.push({ name: unit.name, state: unit.state, job: unit.job });
            }
        }
    }
    const target = modules
        .flatMap((module) => module.units)
        .find((unit) => !unit.template && unit.kind === 'target' && unit.name.endsWith(`.robot${suffix}`));
    return {
        units,
        ready: target?.state === 'active' && units.every((unit) => !unit.job),
        failed: units.filter((unit) => unit.state === 'failed').map((unit) => unit.name),
    };
}

/** Fetch the running instances from lucyd. */
export async function fetchInstances(client: LucydClient): Promise<InstanceInfo[]> {
    const reply = await client.request({ cmd: 'instances' });
    if (reply.kind !== 'instances') throw new Error(`unexpected reply kind: ${reply.kind}`);
    return reply.instances;
}

/** Start a robot instance: `<template><instance>` with the robot module as argument. */
export function startRobot(
    client: LucydClient,
    template: string,
    instance: string,
    robotModule: string,
): Promise<unknown> {
    return client.request({ cmd: 'start', unit: `${template}${instance}`, arg: robotModule });
}

/** Stop a robot instance. */
export function stopRobot(client: LucydClient, template: string, instance: string): Promise<unknown> {
    return client.request({ cmd: 'stop', unit: `${template}${instance}` });
}
