/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/**
 * What the control page can launch, as pure data: the tagged units of every module,
 * one section per tag. lucy-tui's Launch tab starts the same units
 * (apps/lucyd/crates/lucy-tui/src/launch.rs).
 * The robot section feeds the robot and backend menus of the 3D view.
 * A template that takes a robot module runs as `<template><robot>` with the robot
 * as argument, the instance name lucy-tui and lucyctl users get too.
 */

import type { ActiveState, Command, InstanceInfo, JobKind, ModuleInfo, UnitSummary } from './types.ts';

/** The unit serving this page: stopping it from here would close the page. */
export const PANEL_UNIT = 'control_panel.dev';
const PANEL_MODULE = 'control_panel';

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

function allUnits(modules: ModuleInfo[]): UnitSummary[] {
    return modules.flatMap((module) => module.units);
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
            takesRobot: units.some((unit) => unit.template && unit.arg_module_type !== undefined),
        }))
        .sort((a, b) => Number(b.takesRobot) - Number(a.takesRobot));
}

/** Installed modules a tagged template takes as argument, e.g. the robot modules. */
export function launchRobots(modules: ModuleInfo[]): string[] {
    const types = new Set(
        allUnits(modules)
            .filter((unit) => unit.template && (unit.tags?.length ?? 0) > 0 && unit.arg_module_type)
            .map((unit) => unit.arg_module_type as string),
    );
    return modules
        .filter((module) => types.has(module.module_type))
        .map((module) => module.id)
        .sort();
}

/** The unit to start for `robot`: the template's instance, or the unit itself. */
export function concreteName(unit: UnitSummary, robot: string | undefined): string | undefined {
    if (!unit.template) return unit.name;
    return robot ? `${unit.name}${robot}` : undefined;
}

export function startCommand(unit: UnitSummary, robot: string | undefined): Command | undefined {
    const name = concreteName(unit, robot);
    if (!name) return undefined;
    return unit.template && unit.arg_module_type ? { cmd: 'start', unit: name, arg: robot } : { cmd: 'start', unit: name };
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
            const robot = instances.find((entry) => entry.instance === instance)?.arg ?? instance;
            return { name: candidate.name, state: candidate.state, job: candidate.job, robot };
        });
}

export function liveUnitsOf(modules: ModuleInfo[], instances: InstanceInfo[], unit: UnitSummary): RunningUnit[] {
    return unitsOf(modules, instances, unit).filter(isLive);
}

export interface StartPlan {
    /** Units to stop first: lucyd refuses a second robot while one is live, even stopping. */
    stops: string[];
    start: Command & { cmd: 'start' };
}

/**
 * Starting `unit` for `robot`: in a robot section, whatever else of the section
 * is live (another backend, or this one with another robot) is stopped first.
 */
export function planStart(
    modules: ModuleInfo[],
    instances: InstanceInfo[],
    section: LaunchSection,
    unit: UnitSummary,
    robot: string | undefined,
): StartPlan | undefined {
    const start = startCommand(unit, robot);
    if (!start || start.cmd !== 'start') return undefined;
    const peers = section.takesRobot ? section.units : [unit];
    const stops = peers
        .flatMap((peer) => liveUnitsOf(modules, instances, peer))
        .map((running) => running.name)
        .filter((name) => name !== start.unit);
    return { stops, start };
}

/**
 * What Stop Lucy stops, robots before the panel: the page's own socket goes down with
 * the panel. lucyd itself stays up, it refuses `shutdown` from a browser.
 */
export function stopOrder(modules: ModuleInfo[]): string[] {
    const live = allUnits(modules).filter((unit) => !unit.template && isLive(unit));
    const isPanel = ({ module }: UnitSummary) => module === PANEL_MODULE;
    const instanceOf = ({ name }: UnitSummary) => name.split('@')[1] ?? name;
    const robots = live.filter((unit) => !isPanel(unit));
    const targets = robots.filter(({ kind }) => kind === 'target');
    const held = new Set(targets.map(instanceOf));
    return [
        ...targets.filter(({ tags }) => tags?.length),
        ...targets.filter(({ tags }) => !tags?.length),
        // A target stops its own units in order: only those a failed start left behind are named.
        ...robots.filter((unit) => unit.kind !== 'target' && !held.has(instanceOf(unit))),
        ...live.filter(isPanel).sort((a, b) => Number(b.kind === 'target') - Number(a.kind === 'target')),
    ].map(({ name }) => name);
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
