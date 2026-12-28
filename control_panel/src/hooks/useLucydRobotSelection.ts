/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import catalog from 'virtual:lucy-catalog';
import { useRobotInstancesContext } from '../contexts/RobotInstancesContext.tsx';
import { instanceStack } from '../Services/lucyd/instances.ts';
import { allStopped, launchRobots, launchSections, liveUnitsOf, planStart, shortName } from '../Services/lucyd/launch.ts';
import type { StartPlan } from '../Services/lucyd/launch.ts';
import type { Reply, UnitSummary } from '../Services/lucyd/types.ts';
import { lucydStackStatus } from '../Utils/lucydStackStatus.ts';
import type { LucyModules } from '../Utils/lucyModules.ts';
import { moduleNames } from '../Utils/robotPackages.ts';
import type { RobotList } from '../Utils/robotPackages.ts';
import type { StackStatus } from '../Utils/stackStatus.ts';
import { forgetRobotModel } from './useRobotModel.ts';

const SWITCH_TIMEOUT_MS = 180_000;
const supportedRobots = catalog.filter(({ module_type }) => module_type === 'robot').map(({ id }) => id);

interface Launch {
    plan: StartPlan;
    backend: UnitSummary;
    robot: string;
    switches: 'robot' | 'backend';
    phase: 'stopping' | 'starting' | 'started';
    /** The instance lucyd started, known once it answered. */
    instance?: string;
    error: string | null;
}

export interface LucydRobotSelection {
    /** The robot running, starting or picked; empty while there is none to name. */
    robotPackage: string;
    robots: RobotList;
    lucyModules: LucyModules;
    stackStatus: StackStatus;
    noRobot: boolean;
    switchingTo: string | null;
    switchingBackend: string | null;
    switchTimedOut: boolean;
    selectRobot: (robotPackage: string) => void;
    selectBackend: (backend: string) => void;
    dismissSwitch: () => void;
}

const NOTHING_PICKED: { backend?: string; robot?: string } = {};

const messageOf = (error: unknown): string => (error instanceof Error ? error.message : String(error));

export function useLucydRobotSelection(isConnected: boolean): LucydRobotSelection | null {
    const { client, status, modules, instances, isListed, selected, select } = useRobotInstancesContext();
    const [launch, setLaunch] = useState<Launch | null>(null);
    const launchRef = useRef<Launch | null>(null);
    // Chosen while no robot runs: the start waits for both.
    const [picked, setPicked] = useState(NOTHING_PICKED);
    const [switchTimedOut, setSwitchTimedOut] = useState<boolean>(false);

    const section = useMemo(() => launchSections(modules).find((entry) => entry.takesRobot), [modules]);
    const backends = useMemo(() => section?.units ?? [], [section]);
    const available = useMemo(() => launchRobots(modules), [modules]);
    const running = useMemo(() => {
        for (const backend of backends) {
            const unit = liveUnitsOf(modules, instances, backend).find((entry) => entry.robot);
            if (unit?.robot) {
                const isStopping = unit.job === 'stop' || unit.state === 'deactivating';
                return { backend, robot: unit.robot, instance: unit.name.slice(backend.name.length), isStopping };
            }
        }
        return null;
    }, [backends, modules, instances]);

    const connectedRobot = isConnected
        ? instances.find(({ instance }) => instance === selected)?.args?.find((arg) => available.includes(arg))
        : undefined;
    const activeRobot = running?.robot ?? connectedRobot ?? '';
    const pickedRobot = picked.robot && available.includes(picked.robot) ? picked.robot : '';
    const robotPackage = activeRobot || pickedRobot;
    const backend = running?.backend
        ?? backends.find((entry) => shortName(entry) === picked.backend)
        ?? (backends.length === 1 ? backends[0] : undefined);

    const updateLaunch = useCallback((next: Launch | null) => {
        launchRef.current = next;
        setLaunch(next);
    }, []);

    const whenDone = useCallback(<T,>(plan: StartPlan, request: Promise<T>, onDone: (current: Launch, reply: T) => void) => {
        const ifCurrent = (run: (current: Launch) => void) => {
            if (launchRef.current?.plan === plan) run(launchRef.current);
        };
        request.then(
            (reply) => ifCurrent((current) => onDone(current, reply)),
            (error: unknown) => ifCurrent((current) => updateLaunch({ ...current, error: messageOf(error) })),
        );
    }, [updateLaunch]);

    const start = useCallback((next: Launch) => {
        if (!client) return;
        updateLaunch({ ...next, phase: 'starting' });
        whenDone(next.plan, client.request(next.plan.start), (current, reply: Reply) => {
            const instance = (reply.kind === 'started' ? reply.unit.split('@')[1] : undefined) ?? current.robot;
            updateLaunch({ ...current, phase: 'started', instance });
            select(instance);
        });
    }, [client, select, updateLaunch, whenDone]);

    const switchTo = useCallback((target: UnitSummary | undefined, robot: string | undefined, switches: Launch['switches']) => {
        if (!client || !section || !target || !robot || launchRef.current) return;
        const plan = planStart(modules, instances, section, target, robot);
        if (!plan) return;
        setPicked({ backend: shortName(target), robot });
        setSwitchTimedOut(false);
        const next: Launch = { plan, backend: target, robot, switches, phase: 'stopping', error: null };
        if (plan.stops.length === 0) {
            start(next);
            return;
        }
        updateLaunch(next);
        const stops = plan.stops.map((unit) => client.request({ cmd: 'stop', unit }));
        whenDone(plan, Promise.all(stops), () => undefined);
    }, [client, section, modules, instances, start, updateLaunch, whenDone]);

    useEffect(() => {
        if (launch?.phase === 'stopping' && !launch.error && allStopped(modules, launch.plan.stops)) start(launch);
    }, [launch, modules, start]);

    const instance = launch?.instance ?? launch?.robot ?? running?.instance ?? selected ?? '';
    const stack = useMemo(() => instanceStack(modules, instance), [modules, instance]);
    const isLaunchReady = launch?.phase === 'started' && stack.ready
        && running?.backend.name === launch.backend.name && running.robot === launch.robot;
    useEffect(() => {
        if (isLaunchReady) updateLaunch(null);
    }, [isLaunchReady, updateLaunch]);

    const switching = launch !== null;
    useEffect(() => {
        if (running && !switching) setPicked(NOTHING_PICKED);
    }, [running, switching]);

    useEffect(() => {
        if (!switching) return;
        const timer = setTimeout(() => setSwitchTimedOut(true), SWITCH_TIMEOUT_MS);
        return () => clearTimeout(timer);
    }, [switching]);

    const didStartFail = launch?.phase === 'started' && running === null && stack.failed.length > 0;
    const failure = launch?.error ?? (didStartFail ? stack.failed.join(', ') : null);
    const noRobot = launch === null && running === null && !isConnected;

    const stackStatus = useMemo<StackStatus>(() => {
        const choices = { backend: backend ? shortName(backend) : '', backends: backends.map(shortName) };
        const notReady = { ready: false, label: '', ...choices };
        if (launch && launch.phase !== 'started' && failure === null) {
            return { ...notReady, robot: launch.robot, status: 'loading' };
        }
        if (!launch && !running) {
            return { ...notReady, robot: activeRobot, status: isConnected ? 'running' : 'stopped', ready: isConnected };
        }
        if (!launch && running?.isStopping) return { ...notReady, robot: activeRobot, status: 'stopping' };
        return { ...lucydStackStatus(launch?.robot ?? activeRobot, stack, failure), ...choices };
    }, [backend, backends, launch, failure, running, activeRobot, isConnected, stack]);

    const robots = useMemo<RobotList>(
        () => ({ active: running?.robot ?? '', available, supported: supportedRobots, names: moduleNames(modules) }),
        [running, available, modules],
    );

    const lucyModules = useMemo<LucyModules>(() => ({ modules: catalog, installed: modules.map(({ id }) => id) }), [modules]);

    const selectRobot = useCallback((robot: string) => {
        forgetRobotModel();
        if (backend) switchTo(backend, robot, 'robot');
        else setPicked({ robot });
    }, [backend, switchTo]);

    const selectBackend = useCallback((id: string) => {
        const robot = running?.robot ?? pickedRobot;
        if (robot) switchTo(backends.find((entry) => shortName(entry) === id), robot, 'backend');
        else setPicked({ backend: id });
    }, [running, pickedRobot, backends, switchTo]);

    const dismissSwitch = useCallback(() => {
        updateLaunch(null);
        setPicked(({ backend: kept }) => ({ backend: kept }));
        select(undefined);
    }, [updateLaunch, select]);

    const isServedByLucyd = switching || running !== null || selected !== undefined || !isConnected;
    if (status !== 'connected' || !isListed || backends.length === 0 || !isServedByLucyd) return null;
    return {
        robotPackage,
        robots,
        lucyModules,
        stackStatus,
        noRobot,
        switchingTo: launch?.switches === 'robot' ? launch.robot : null,
        switchingBackend: launch?.switches === 'backend' ? shortName(launch.backend) : null,
        switchTimedOut,
        selectRobot,
        selectBackend,
        dismissSwitch,
    };
}
