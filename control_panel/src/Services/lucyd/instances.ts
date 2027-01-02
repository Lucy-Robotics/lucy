/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { LucydClient } from './client.ts';
import type { InstanceInfo, ModuleInfo, UnitSummary } from './types.ts';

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
            if (unit.template && isRobotTagged(unit) && unit.args?.some(({ module_type }) => module_type === 'robot') && !unit.unavailable) {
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
 * The lucy_api port allocated to `instance`: the port of its
 * `core.api@<instance>` unit, or undefined when the instance has none.
 */
export function apiPort(instances: InstanceInfo[], instance: string): number | undefined {
    const info = instances.find((entry) => entry.instance === instance);
    const port = info?.ports?.find((entry) => entry.unit.endsWith(`.api@${instance}`));
    return port?.port;
}

/** Range lucyd allocates instance ports from; the dev proxy refuses anything else. */
export const INSTANCE_PORT_RANGE = { min: 21000, max: 21999 } as const;

/**
 * WebSocket URL of an instance's lucy_api, through the panel's own origin
 * (`/api-port/<port>/ros`, proxied by Vite to 127.0.0.1:<port>). A direct
 * `ws://host:port` would need every instance port reachable from the browser and
 * would be blocked as mixed content on an https panel. Serving the same path in
 * production is a reverse-proxy concern, outside this change.
 */
export function apiWsUrl(port: number, origin?: { protocol: string; host: string }): string {
    const where = origin ?? (typeof window === 'undefined' ? { protocol: 'http:', host: '127.0.0.1' } : window.location);
    return `${where.protocol === 'https:' ? 'wss:' : 'ws:'}//${where.host}/api-port/${port}/ros`;
}

function robotUnitOf(modules: ModuleInfo[], instance: string, isCandidate: (unit: UnitSummary) => boolean): UnitSummary | undefined {
    const suffix = `@${instance}`;
    const candidates = modules.flatMap((module) =>
        module.units
            .filter((unit) => unit.name.endsWith(suffix) && isCandidate(unit))
            .map((unit) => ({ unit, moduleType: module.module_type })),
    );
    const robotTarget = ({ unit }: { unit: UnitSummary }) => unit.name.endsWith(`.robot${suffix}`);
    const root =
        candidates.find(({ unit }) => isRobotTagged(unit)) ??
        candidates.find((entry) => robotTarget(entry) && entry.moduleType === 'robot') ??
        candidates.find(robotTarget);
    return root?.unit;
}

/** lucyd told which unit launched `instance`: it is live, or it failed. */
export function isRobotListed(modules: ModuleInfo[], instance: string): boolean {
    return robotUnitOf(modules, instance, (unit) => isLive(unit) || unit.state === 'failed') !== undefined;
}

/**
 * The template of the unit that launched `instance`, so Stop takes the whole
 * instance down: its live `robot`-tagged target (`lucy.hardware@arm` ->
 * `lucy.hardware@`), else its live robot module target, else any live `*.robot@`.
 */
export function robotTemplateOf(modules: ModuleInfo[], instance: string): string | undefined {
    const root = robotUnitOf(modules, instance, isLive);
    return root?.name.slice(0, root.name.length - instance.length);
}

/** Where an instance stands, as the control page shows it. */
export interface InstanceStack {
    /** The unit that launched the instance is active, nothing of the instance has a pending job and its backend restarts no unit. */
    ready: boolean;
    /** The unit that launched the instance failed: what it started may still run. */
    hasCrashed: boolean;
    /** Units that failed: a target stays active when a `wants` member fails, so they must be shown. */
    failed: string[];
}

/** Whether the robot of `instance` is up, from its concrete units (`<module>.<unit>@<instance>`). */
export function instanceStack(modules: ModuleInfo[], instance: string): InstanceStack {
    const suffix = `@${instance}`;
    const unitsOf = (from: ModuleInfo[]) => from.flatMap((module) => module.units).filter((unit) => !unit.template && unit.name.endsWith(suffix));
    const units = unitsOf(modules);
    // Only the backend: an addon or the bridge of an unplugged board restarts for ever beside a robot that runs.
    const isBackendRestarting = unitsOf(modules.filter((module) => module.module_type === 'backend')).some((unit) => unit.state === 'activating');
    const template = robotTemplateOf(modules, instance);
    const root = template === undefined ? undefined : units.find((unit) => unit.name === `${template}${instance}`);
    return {
        ready: root?.state === 'active' && !isBackendRestarting && units.every((unit) => !unit.job),
        hasCrashed: template === undefined && isRobotListed(modules, instance),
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
    return client.request({ cmd: 'start', unit: `${template}${instance}`, args: [robotModule] });
}

/** Stop a robot instance. */
export function stopRobot(client: LucydClient, template: string, instance: string): Promise<unknown> {
    return client.request({ cmd: 'stop', unit: `${template}${instance}` });
}
