/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/**
 * What the control page can launch, as pure data: the tagged units of every module,
 * one section per tag. lucy-tui's Launch tab starts the same units
 * (apps/lucyd/crates/lucy-tui/src/launch.rs).
 * The robot section feeds the robot and backend menus of the 3D view.
 * A template that takes a robot module starts with the robot as argument, and lucyd
 * names the instance, as for lucy-tui and lucyctl users.
 */

import type { ActiveState, Command, InstanceInfo, JobKind, ModuleInfo, UnitSummary } from './types.ts';

/** The unit serving this page: stopping it from here would close the page. */
export const PANEL_UNIT = 'control_panel.dev';

type StartCommand = Command & { cmd: 'start' };

export interface LaunchSection {
    tag: string;
    units: UnitSummary[];
    /** A section of robot templates: one choice at a time (the `robot` tag is exclusive). */
    takesRobot: boolean;
}

/** A concrete unit started from a launch entry, with the robot it runs. */
export interface RunningUnit {
    name: string;
    state: ActiveState;
    job?: JobKind;
    robot?: string;
}

export function allUnits(modules: ModuleInfo[]): UnitSummary[] {
    return modules.flatMap((module) => module.units);
}

function robotPosition(unit: UnitSummary): number {
    return (unit.args ?? []).findIndex((arg) => arg.module_type !== undefined);
}

export function isLive(unit: { state: ActiveState; job?: JobKind }): boolean {
    return unit.job !== undefined || (unit.state !== 'inactive' && unit.state !== 'failed');
}

/** Name without its module and instance, e.g. `lucy.emulator@` -> `emulator`. */
export function shortName(unit: UnitSummary): string {
    const prefix = `${unit.module}.`;
    const name = unit.name.startsWith(prefix) ? unit.name.slice(prefix.length) : unit.name;
    return name.split('@')[0];
}

/** The catalog module behind a backend of the menu: Gazebo's unit is `lucy.simulation@`. */
export function backendModule(backend: string): string {
    return backend === 'simulation' ? 'gazebo' : backend;
}

/** Robot sections first, then the other tags in alphabetical order. */
export function launchSections(modules: ModuleInfo[]): LaunchSection[] {
    const byTag = new Map<string, UnitSummary[]>();
    for (const unit of allUnits(modules)) {
        if (unit.instance_of || unit.unavailable || unit.name === PANEL_UNIT) continue;
        for (const tag of unit.tags ?? []) {
            byTag.set(tag, [...(byTag.get(tag) ?? []), unit]);
        }
    }
    return [...byTag.entries()]
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([tag, units]) => ({
            tag,
            units,
            takesRobot: units.some((unit) => unit.template && robotPosition(unit) >= 0),
        }))
        .sort((a, b) => Number(b.takesRobot) - Number(a.takesRobot));
}

/** Installed modules a tagged template takes as argument, e.g. the robot modules. */
export function launchRobots(modules: ModuleInfo[]): string[] {
    const types = new Set(
        allUnits(modules)
            .filter((unit) => unit.template && (unit.tags?.length ?? 0) > 0)
            .flatMap((unit) => unit.args ?? [])
            .flatMap((arg) => arg.module_type ?? []),
    );
    return modules
        .filter((module) => types.has(module.module_type))
        .map((module) => module.id)
        .sort();
}

/** The robot lacks what this backend needs, e.g. the physics of Gazebo. */
export function refusesRobot(unit: UnitSummary, robot: string): boolean {
    return (unit.args ?? []).some(({ refused }) => refused?.includes(robot));
}

/** Starts `unit` for `robot`: lucyd names the instance, the other arguments keep their default. */
export function startCommand(unit: UnitSummary, robot: string | undefined): StartCommand | undefined {
    if (!unit.template) return { cmd: 'start', unit: unit.name };
    if (!robot) return undefined;
    const declared = unit.args ?? [];
    const last = declared.map((arg) => arg.module_type !== undefined).lastIndexOf(true);
    const args = declared.slice(0, last + 1).map((arg) => (arg.module_type ? robot : (arg.default ?? '')));
    return { cmd: 'start', unit: unit.name, args };
}

/**
 * The concrete units of an entry that are not plainly stopped: the unit itself,
 * or every instance of the template, whatever robot it was started with.
 */
export function unitsOf(modules: ModuleInfo[], instances: InstanceInfo[], unit: UnitSummary): RunningUnit[] {
    if (!unit.template) {
        return unit.state === 'inactive' && !unit.job ? [] : [{ name: unit.name, state: unit.state, job: unit.job }];
    }
    return allUnits(modules)
        .filter((candidate) => candidate.instance_of === unit.name)
        .filter((candidate) => candidate.state !== 'inactive' || candidate.job)
        .map((candidate) => {
            const instance = candidate.name.slice(unit.name.length);
            const args = instances.find((entry) => entry.instance === instance)?.args;
            const robot = args?.[Math.max(robotPosition(unit), 0)] ?? instance;
            return { name: candidate.name, state: candidate.state, job: candidate.job, robot };
        });
}

export function liveUnitsOf(modules: ModuleInfo[], instances: InstanceInfo[], unit: UnitSummary): RunningUnit[] {
    return unitsOf(modules, instances, unit).filter(isLive);
}

/** The robot lucyd runs, on which backend and under which instance name. */
export interface RunningRobot {
    backend: UnitSummary;
    robot: string;
    instance: string;
    isStopping: boolean;
}

function robotsOf(modules: ModuleInfo[], instances: InstanceInfo[], unitsOfBackend: typeof unitsOf): RunningRobot[] {
    const backends = launchSections(modules).find(({ takesRobot }) => takesRobot)?.units ?? [];
    return backends.flatMap((backend) => unitsOfBackend(modules, instances, backend).flatMap(({ name, state, job, robot }) => (
        robot ? [{ backend, robot, instance: name.slice(backend.name.length), isStopping: job === 'stop' || state === 'deactivating' }] : []
    )));
}

/** The robot of the `selected` instance, null once it failed; the first one that runs when that instance has none. */
export function runningRobot(modules: ModuleInfo[], instances: InstanceInfo[], selected?: string): RunningRobot | null {
    const running = robotsOf(modules, instances, liveUnitsOf);
    const hasRobot = selected !== undefined && robotOfInstance(modules, instances, selected) !== undefined;
    return (hasRobot ? running.find(({ instance }) => instance === selected) : running[0]) ?? null;
}

/** The robot `instance` was started with, even one that failed: its API may still answer. */
export function robotOfInstance(modules: ModuleInfo[], instances: InstanceInfo[], instance: string): RunningRobot | undefined {
    return [...robotsOf(modules, instances, liveUnitsOf), ...robotsOf(modules, instances, unitsOf)]
        .find((robot) => robot.instance === instance);
}

export interface StartPlan {
    /**
     * Units to stop first: lucyd refuses a second robot while one is live, even stopping,
     * and a robot that failed leaves the rest of its units running.
     */
    stops: string[];
    start: StartCommand;
}

/**
 * Starting `unit` for `robot`: in a robot section, whatever else of the section
 * is live or failed (another backend, or this one with another robot) is stopped first.
 * While another start is being interrupted, what is wanted may be stopping already: it starts anew.
 */
export function planStart(
    modules: ModuleInfo[],
    instances: InstanceInfo[],
    section: LaunchSection,
    unit: UnitSummary,
    robot: string | undefined,
    isInterrupting = false,
): StartPlan | undefined {
    const start = startCommand(unit, robot);
    if (!start) return undefined;
    const peers = section.takesRobot ? section.units : [unit];
    const up = peers.flatMap((peer) => unitsOf(modules, instances, peer).map((running) => ({ peer, running })));
    const wanted = isInterrupting ? undefined : up.find(({ peer, running }) => isLive(running) && peer.name === unit.name && (!unit.template || running.robot === robot));
    const stops = up.filter((entry) => entry !== wanted).map(({ running }) => running.name);
    // Already running, maybe under another instance name: lucyd would start a second one.
    return { stops, start: wanted ? { cmd: 'start', unit: wanted.running.name } : start };
}

/** What lucyd is still stopping of the instances of `stops`: a target goes down before the units it started. */
export function stillStopping(modules: ModuleInfo[], stops: string[]): string[] {
    const instanceOf = (name: string) => name.split('@')[1];
    const instances = new Set(stops.map(instanceOf));
    return allUnits(modules)
        .filter(({ name, state, job }) => (job === 'stop' || state === 'deactivating') && instances.has(instanceOf(name)))
        .map(({ name }) => name);
}

/** Every unit in `names` is down (inactive or failed, no job left): the held start can go. */
export function allStopped(modules: ModuleInfo[], names: Iterable<string>): boolean {
    const units = allUnits(modules);
    for (const name of names) {
        const unit = units.find((candidate) => candidate.name === name);
        if (unit && isLive(unit)) return false;
    }
    return true;
}
