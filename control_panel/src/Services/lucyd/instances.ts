/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { LucydClient } from './client.ts';
import type { InstanceInfo, ModuleInfo } from './types.ts';

/** A `*.robot@` template found in the module list, e.g. `emulator.robot@`. */
export interface RobotTemplate {
    module: string;
    /** Full template name including the trailing @, e.g. `emulator.robot@`. */
    template: string;
}

/** All backend templates that start a robot, from a lucyd `list` reply. */
export function robotTemplates(modules: ModuleInfo[]): RobotTemplate[] {
    const templates: RobotTemplate[] = [];
    for (const module of modules) {
        for (const unit of module.units) {
            if (unit.template && unit.name.endsWith('.robot@')) {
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
    const port = info?.ports.find((entry) => entry.unit.endsWith(`.rosbridge@${instance}`));
    return port?.port;
}

/** WebSocket URL of an instance's rosbridge, reachable from the panel host. */
export function rosbridgeWsUrl(port: number, host?: string): string {
    const target = host ?? (typeof window === 'undefined' ? '127.0.0.1' : window.location.hostname);
    return `ws://${target}:${port}`;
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
