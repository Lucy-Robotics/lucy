/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useRef, useState } from 'react';
import type { JointControlState } from '@panel/Constants/robotTypes.ts';
import type { ControlPage } from '@panel/features/panelModules.ts';
import { useTopic } from '@panel/hooks/useTopic.ts';
import { subscribeToJointLoads } from '@panel/Services/ros/handlers/DynamicJointState.handler.ts';
import { RobotDescriptionHandler } from '@panel/Services/ros/handlers/RobotDescription.handler.ts';
import type { JoyState } from './bindings.ts';
import { JOY_TOPIC, type GamepadStatus } from './gamepadNode.ts';
import { drivingSource } from './gamepadSource.ts';
import { gripperArm } from './gripperSpeeds.ts';
import { gripperVelocity, isHeld, jointSpeeds, pacedSteps, triggerAngles } from './jointSpeeds.ts';
import { jointTarget, loadedJaws, triggerGoals, type Angles } from './jointTarget.ts';
import { readBrowserGamepad } from './useBrowserGamepad.ts';
import { readScreenJoy } from './screenJoy.ts';
import { UNPLUGGED_WHEN_SILENT_MS } from './useCarJoy.ts';
import { useGripFeel } from './useGripFeel.ts';
import { viewTurn } from './viewTurn.ts';

export const TICK_MS = 50;
const REACH_MS = 2 * TICK_MS;
const JOY_LOST_MS = 200;
const JOINT_STATES_MS = 33;

interface JointState {
    name: string[];
    position: number[];
}

export const DRIVING_REASON = 'The gamepad moves the arm: release the deadman to use the sliders';

export function useJointDrive(page: ControlPage, status: GamepadStatus | null, paused: boolean): { driving: boolean; fine: boolean } {
    const [driving, setDriving] = useState(false);
    const [fine, setFine] = useState(false);
    const latest = useRef({ page, status, paused });
    latest.current = { page, status, paused };
    const robotJoy = useRef<{ joy: JoyState; at: number } | null>(null);
    const feel = useGripFeel();
    const live = page.isSending && !!status?.actions.some(({ joint, along }) => joint || along);
    const lowest = status?.lowest_mm;
    const arm = useRef<ReturnType<typeof gripperArm>>(null);

    useTopic<JoyState>(JOY_TOPIC, 'sensor_msgs/msg/Joy', live, (joy) => {
        robotJoy.current = { joy, at: performance.now() };
    });

    const measured = useRef(new Map<string, number>());
    const onMeasured = useRef<(() => void) | null>(null);
    useTopic<JointState>('/joint_states', 'sensor_msgs/msg/JointState', live, ({ name, position }) => {
        name.forEach((joint, i) => measured.current.set(joint, position[i]));
        onMeasured.current?.();
    }, { throttleMs: JOINT_STATES_MS });

    const loads = useRef<ReadonlyMap<string, number>>(new Map());
    useEffect(() => {
        if (!live) return;
        const unsubscribe = subscribeToJointLoads((byJoint) => { loads.current = byJoint; });
        return () => {
            unsubscribe();
            loads.current = new Map();
        };
    }, [live]);

    useEffect(() => {
        if (!live || typeof lowest !== 'number') return;
        const unsubscribe = RobotDescriptionHandler.getInstance().subscribe((urdf) => {
            arm.current = urdf ? gripperArm(urdf, lowest / 1000) : null;
        });
        return () => {
            unsubscribe();
            arm.current = null;
        };
    }, [live, lowest]);

    useEffect(() => {
        if (!live) return;
        measured.current.clear();
        robotJoy.current = null;
        const target = jointTarget();
        const triggers = triggerGoals();
        const view = viewTurn();
        const steps = pacedSteps();
        let armed = { car: false, browser: false, screen: false };
        let stepped: string[] = [];
        let previous: JoyState | null = null;
        let mapping = JSON.stringify(latest.current.status!.controls);
        let isFine = false;
        let wasFineHeld = true;
        const since = performance.now();
        let last = since;

        const jointsNow = () => latest.current.page.joints
            .map((joint) => ({ ...joint, actualValue: measured.current.get(joint.name) ?? joint.actualValue }));
        const settle = (pose: Angles) => {
            const { page } = latest.current;
            if (Object.keys(pose).length === 0 || !page.isSending) return;
            page.publishPose(pose, REACH_MS);
            page.loadPose(pose);
        };
        const stop = (joints: JointControlState[], isLifted = false) => settle({ ...target.stop(joints), ...triggers.stop(joints, isLifted) });
        const tick = () => {
            const { page, status, paused } = latest.current;
            const { controls, actions, speed_scale } = status!;
            const joints = jointsNow();
            const now = performance.now();
            const seconds = Math.min(now - last, REACH_MS) / 1000;
            last = now;
            const onRobot = robotJoy.current && now - robotJoy.current.at < JOY_LOST_MS ? robotJoy.current.joy : null;
            const joys = { car: onRobot, browser: document.hidden ? null : readBrowserGamepad()?.joy ?? null, screen: readScreenJoy() };
            const isSilent = now - (robotJoy.current?.at ?? since) >= UNPLUGGED_WHEN_SILENT_MS;
            const source = joys.screen ? 'screen' : drivingSource({ car: isSilent ? false : robotJoy.current && true, browser: !!joys.browser });
            const joy = joys[source];
            const isFineHeld = !joy || !!isHeld(joy, controls, 'fine');
            isFine = !!joy && (isFineHeld && !wasFineHeld ? !isFine : isFine);
            wasFineHeld = isFineHeld;
            setFine(isFine);
            if (JSON.stringify(controls) !== mapping) {
                mapping = JSON.stringify(controls);
                armed = { car: false, browser: false, screen: false };
            }
            const isStopped = Object.values(joys).some((each) => isHeld(each, controls, 'stop'));
            const armedNow = (each: keyof typeof joys) =>
                !!joys[each] && !isStopped && (!paused || each === 'screen') && (armed[each] || !isHeld(joys[each], controls, 'deadman'));
            armed = { car: armedNow('car'), browser: armedNow('browser'), screen: armedNow('screen') };
            const drives = armed[source] && isHeld(joy, controls, 'deadman') && page.drivingReasons.every((reason) => reason === DRIVING_REASON);
            setDriving(drives);
            target.watchGrips(loadedJaws(actions, loads.current), joints);
            const before = previous;
            previous = joy;
            if (!joy || !drives) {
                feel(0);
                view.release();
                steps.drop();
                stop(joints, !!joys.screen?.isLifted && !isStopped);
                return;
            }
            const { velocity, step } = gripperVelocity(joy, before, controls, actions, isFine, speed_scale);
            const stepVelocity = steps.velocity(step, seconds);
            const own = jointSpeeds(joy, controls, actions, isFine, speed_scale);
            const ownJoints = new Set(actions.flatMap(({ joint }) => joint ?? []));
            const reach = arm.current?.speeds(view.apply(velocity.add(stepVelocity), actions), own, ownJoints, joints, target.of, seconds) ?? {};
            const speeds = { ...own, ...reach };
            const moved = target.advance(speeds, joints, seconds, stepped, Object.keys(reach));
            stepped = stepVelocity.lengthSq() > 0 ? Object.keys(reach) : [];
            const goals = triggerAngles(joy, controls, actions, joints);
            const isFollowing = triggers.follow(goals, joints);
            feel(isHeld(joys.browser, controls, 'deadman') ? triggers.pressure(actions, loads.current) : 0);
            if (!moved && !isFollowing) return;
            const pose = { ...moved ?? target.hold(joints), ...goals };
            if (isFollowing || Object.keys(speeds).length === 0) settle(pose);
            else page.publishPose(pose, REACH_MS);
        };
        const timer = setInterval(tick, TICK_MS);
        onMeasured.current = () => {
            if (document.hidden && performance.now() - last >= TICK_MS) tick();
        };
        return () => {
            onMeasured.current = null;
            clearInterval(timer);
            feel(0);
            stop(jointsNow());
            setDriving(false);
            setFine(false);
        };
    }, [live, feel]);

    return { driving, fine };
}
