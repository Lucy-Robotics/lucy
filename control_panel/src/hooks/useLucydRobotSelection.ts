/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import catalog from 'virtual:lucy-catalog';
import { useRobotInstancesContext } from '../contexts/RobotInstancesContext.tsx';
import { printedByFailed } from '../Services/lucyd/failure.ts';
import { instanceStack } from '../Services/lucyd/instances.ts';
import { allStopped, launchRobots, launchSections, planStart, refusesRobot, shortName, stillStopping } from '../Services/lucyd/launch.ts';
import type { StartPlan } from '../Services/lucyd/launch.ts';
import type { Reply, UnitSummary } from '../Services/lucyd/types.ts';
import { HARDWARE_BACKEND } from '../Utils/backendSwitchMenu.ts';
import { lucydStackStatus } from '../Utils/lucydStackStatus.ts';
import type { LucyModules } from '../Utils/lucyModules.ts';
import { moduleNames } from '../Utils/robotPackages.ts';
import type { BackendTags } from '../Utils/backendGroups.ts';
import type { RobotList } from '../Utils/robotPackages.ts';
import type { StackStatus } from '../Utils/stackStatus.ts';
import { forgetRobotModel } from './useRobotModel.ts';

const SWITCH_TIMEOUT_MS = 180_000;
const supportedRobots = catalog.filter(({ module_type }) => module_type === 'robot').map(({ id }) => id);

interface Launch {
    plan: StartPlan;
    backend: UnitSummary;
    robot: string;
    phase: 'stopping' | 'starting' | 'started';
    /** The units that must be down before the start, known once lucyd accepted the stops. */
    waitsFor?: string[];
    /** Units lucyd reported failed since this start, the cause first. Others may still be failed from an earlier one. */
    failed: string[];
    /** What lucyd was asked to stop or start: another choice has to stop it first. */
    asked: Promise<string[]>;
    /** The instance lucyd started, known once it answered. */
    instance?: string;
    error: string | null;
}

/** A robot picked on a backend it does not run on, with the one that would start it. */
export interface BackendChange {
    robot: string;
    from: string;
    to: string;
}

interface FailedStart {
    plan: StartPlan;
    robot: string;
    lines: string[];
}

export interface LucydRobotSelection {
    /** The robot running, starting or picked; empty while there is none to name. */
    robotPackage: string;
    robots: RobotList;
    lucyModules: LucyModules | null;
    stackStatus: StackStatus;
    noRobot: boolean;
    switchingTo: string | null;
    switchingBackend: string | null;
    switchTimedOut: boolean;
    selectRobot: (robotPackage: string) => void;
    selectBackend: (backend: string) => void;
    restartRobot: (() => void) | null;
    /** The backends that cannot start the robot of the menu. */
    refusedBackends: string[];
    backendTags: BackendTags;
    /** Waits for the user: the robot picked only starts on another backend. */
    backendChange: BackendChange | null;
    answerBackendChange: (isAccepted: boolean) => void;
    failedStart: FailedStart | null;
    dismissFailedStart: () => void;
    dismissSwitch: () => void;
}

const NOTHING_PICKED: { backend?: string; robot?: string } = {};

const messageOf = (error: unknown): string => (error instanceof Error ? error.message : String(error));

export function useLucydRobotSelection(isConnected: boolean): LucydRobotSelection | null {
    const { client, status, modules, instances, running, isListed, selected, select, reloadModules } = useRobotInstancesContext();
    const [launch, setLaunch] = useState<Launch | null>(null);
    const launchRef = useRef<Launch | null>(null);
    // Chosen while no robot runs: the start waits for both.
    const [picked, setPicked] = useState(NOTHING_PICKED);
    const [switchTimedOut, setSwitchTimedOut] = useState<boolean>(false);
    const [failedStart, setFailedStart] = useState<FailedStart | null>(null);
    const [backendChange, setBackendChange] = useState<BackendChange | null>(null);

    const section = useMemo(() => launchSections(modules).find((entry) => entry.takesRobot), [modules]);
    const backends = useMemo(() => section?.units ?? [], [section]);
    const available = useMemo(() => launchRobots(modules), [modules]);

    const connectedRobot = isConnected
        ? instances.find(({ instance }) => instance === selected)?.args?.find((arg) => available.includes(arg))
        : undefined;
    const activeRobot = running?.robot ?? connectedRobot ?? '';
    const pickedRobot = picked.robot && available.includes(picked.robot) ? picked.robot : '';
    // The last choice comes first: the robot that runs may be the one being left.
    const robotPackage = launch?.robot ?? (running?.robot || pickedRobot || activeRobot);
    const backend = launch?.backend
        ?? running?.backend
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
        const request = client.request(next.plan.start);
        const asked = request.then((reply) => (reply.kind === 'started' ? [reply.unit] : []), () => []);
        updateLaunch({ ...next, phase: 'starting', asked });
        whenDone(next.plan, request, (current, reply: Reply) => {
            const instance = (reply.kind === 'started' ? reply.unit.split('@')[1] : undefined) ?? current.robot;
            updateLaunch({ ...current, phase: 'started', instance });
            select(instance);
        });
    }, [client, select, updateLaunch, whenDone]);

    const follow = useCallback((plan: StartPlan, target: UnitSummary, robot: string) => {
        const interrupted = launchRef.current;
        if (!client) return;
        setPicked({ backend: shortName(target), robot });
        setSwitchTimedOut(false);
        const asked = (interrupted?.asked ?? Promise.resolve([])).then((units) => [...new Set([...plan.stops, ...units])]);
        const next: Launch = { plan, backend: target, robot, phase: 'stopping', failed: [], asked, error: null };
        if (!interrupted && plan.stops.length === 0) {
            start(next);
            return;
        }
        updateLaunch(next);
        // lucyd answers a stop before it tells which units follow: only a new list has them all.
        const stop = async () => {
            const units = await asked;
            await Promise.all(units.map((unit) => client.request({ cmd: 'stop', unit })));
            return [...units, ...stillStopping(await reloadModules(), units)];
        };
        whenDone(plan, stop(), (current, waitsFor) => updateLaunch({ ...current, waitsFor }));
    }, [client, start, updateLaunch, whenDone, reloadModules]);

    const switchTo = useCallback((target: UnitSummary | undefined, robot: string | undefined) => {
        const interrupted = launchRef.current;
        if (!section || !target || !robot) return;
        if (interrupted?.backend.name === target.name && interrupted.robot === robot) return;
        const plan = planStart(modules, instances, section, target, robot, interrupted !== null);
        if (plan) follow(plan, target, robot);
    }, [section, modules, instances, follow]);

    useEffect(() => {
        // Another choice made since this render has replaced it.
        if (launchRef.current !== launch) return;
        if (launch?.phase === 'stopping' && !launch.error && launch.waitsFor && allStopped(modules, launch.waitsFor)) start(launch);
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

    const plan = launch?.plan;
    useEffect(() => {
        if (!plan) return;
        const timer = setTimeout(() => setSwitchTimedOut(true), SWITCH_TIMEOUT_MS);
        return () => clearTimeout(timer);
    }, [plan]);

    useEffect(() => {
        // From the event and not from `stack`: a unit can fail again before a render shows it starting.
        return client?.onEvent((event) => {
            const current = launchRef.current;
            if (!current || current.phase === 'stopping' || event.event !== 'state' || event.state !== 'failed' || event.job) return;
            if (!current.failed.includes(event.unit)) updateLaunch({ ...current, failed: [...current.failed, event.unit] });
        });
    }, [client, updateLaunch]);
    const failed = useMemo(() => (launch?.failed ?? []).filter((unit) => stack.failed.includes(unit)), [stack, launch]);
    const didStartFail = launch?.phase === 'started' && running === null && failed.length > 0;
    const failure = launch?.error ?? (didStartFail ? failed.join(', ') : null);
    // A robot always runs: the simulated one takes over from a real one that did not start.
    const fallback = launch && shortName(launch.backend) === HARDWARE_BACKEND
        ? backends.find((entry) => shortName(entry) !== HARDWARE_BACKEND)
        : undefined;
    useEffect(() => {
        if (!client || !launch || failure === null) return;
        let isCurrent = true;
        const report = (lines: string[]) => {
            // When the simulated robot fails in turn, why the real one did stays.
            if (isCurrent) setFailedStart((first) => ({ plan: launch.plan, robot: launch.robot, lines: first?.lines ?? lines }));
        };
        if (launch.error !== null) report([launch.error]);
        // A public page may not read the logs, and a unit that could not run printed nothing.
        else printedByFailed(client, failed).then((lines) => report(lines.length > 0 ? lines : [failure]), () => report([failure]));
        return () => {
            isCurrent = false;
        };
    }, [client, launch, failure, failed]);

    const dismissSwitch = useCallback(() => {
        updateLaunch(null);
        setPicked(({ backend: kept }) => ({ backend: kept }));
        select(undefined);
    }, [updateLaunch, select]);

    useEffect(() => {
        if (!launch || failedStart?.plan !== launch.plan) return;
        dismissSwitch();
        if (fallback) switchTo(fallback, launch.robot);
    }, [launch, failedStart, fallback, dismissSwitch, switchTo]);

    const noRobot = launch === null && running === null && !isConnected;

    const stackStatus = useMemo<StackStatus>(() => {
        const choices = { backend: backend ? shortName(backend) : '', backends: backends.map(shortName) };
        const notReady = { ready: false, label: '', ...choices };
        if (launch && failure !== null && !fallback) {
            return { ...notReady, robot: launch.robot, status: 'crashed', label: failure };
        }
        if (launch && launch.phase !== 'started') {
            return { ...notReady, robot: launch.robot, status: 'loading' };
        }
        if (!launch && !running && isConnected && stack.hasCrashed) {
            return { ...notReady, robot: activeRobot, status: 'crashed', label: stack.failed.join(', ') };
        }
        if (!launch && !running) {
            return { ...notReady, robot: activeRobot, status: isConnected ? 'running' : 'stopped', ready: isConnected };
        }
        if (!launch && running?.isStopping) return { ...notReady, robot: activeRobot, status: 'stopping' };
        return { ...lucydStackStatus(launch?.robot ?? activeRobot, stack), ...choices };
    }, [backend, backends, launch, failure, fallback, running, activeRobot, isConnected, stack]);

    const robots = useMemo<RobotList>(
        () => ({ active: running?.robot ?? '', available, supported: supportedRobots, names: moduleNames(modules) }),
        [running, available, modules],
    );

    const lucyModules = useMemo<LucyModules | null>(
        () => ({ modules: catalog, installed: modules.map(({ id }) => id) }),
        [modules],
    );

    const startRobot = useCallback((robot: string, target: UnitSummary | undefined) => {
        forgetRobotModel();
        setFailedStart(null);
        if (target) switchTo(target, robot);
        else setPicked({ robot });
    }, [switchTo]);

    const selectRobot = useCallback((robot: string) => {
        // Never the real robot: only a click on its backend starts it.
        const other = backend && refusesRobot(backend, robot)
            ? backends.find((entry) => shortName(entry) !== HARDWARE_BACKEND && !refusesRobot(entry, robot))
            : undefined;
        if (backend && other) setBackendChange({ robot, from: shortName(backend), to: shortName(other) });
        else startRobot(robot, backend);
    }, [backend, backends, startRobot]);

    const answerBackendChange = useCallback((isAccepted: boolean) => {
        setBackendChange(null);
        if (isAccepted && backendChange) startRobot(backendChange.robot, backends.find((entry) => shortName(entry) === backendChange.to));
    }, [backendChange, backends, startRobot]);

    const selectBackend = useCallback((id: string) => {
        setFailedStart(null);
        if (robotPackage) switchTo(backends.find((entry) => shortName(entry) === id), robotPackage);
        else setPicked({ backend: id });
    }, [robotPackage, backends, switchTo]);

    const restart = useCallback(() => {
        if (!running || launchRef.current) return;
        forgetRobotModel();
        setFailedStart(null);
        const unit = `${running.backend.name}${running.instance}`;
        const args = instances.find((entry) => entry.instance === running.instance)?.args;
        follow({ stops: [unit], start: { cmd: 'start', unit, args } }, running.backend, running.robot);
    }, [running, instances, follow]);

    const refusedBackends = useMemo(
        () => backends.filter((entry) => refusesRobot(entry, robotPackage)).map(shortName),
        [backends, robotPackage],
    );

    const backendTags = useMemo<BackendTags>(
        () => Object.fromEntries(backends.map((entry) => [shortName(entry), entry.tags ?? []])),
        [backends],
    );

    const isServedByLucyd = switching || running !== null || selected !== undefined || !isConnected;
    if (status !== 'connected' || !isListed || backends.length === 0 || !isServedByLucyd) return null;
    return {
        robotPackage,
        robots,
        lucyModules,
        stackStatus,
        noRobot,
        switchingTo: launch?.robot ?? null,
        switchingBackend: launch ? shortName(launch.backend) : null,
        switchTimedOut,
        selectRobot,
        selectBackend,
        restartRobot: running && running.instance === selected ? restart : null,
        refusedBackends,
        backendTags,
        backendChange,
        answerBackendChange,
        failedStart,
        dismissFailedStart: () => setFailedStart(null),
        dismissSwitch,
    };
}
