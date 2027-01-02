/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { JointControlState } from '@panel/Constants/robotTypes.ts';
import type { ActionInfo } from './bindings.ts';

export const MAX_LEAD_RAD = 10 * Math.PI / 180;
const JUST_OUTSIDE_RAD = Math.PI / 180;
const TARGETS_ON_THE_WAY = 2;
const READINGS_KEPT = 5;
const STILL_RAD = Math.PI / 180;
const SAME_GOAL_RAD = 1e-3;
const FREE_GAP_RAD = 5 * Math.PI / 180;
const FULL_GAP_RAD = 20 * Math.PI / 180;
const TRAVEL_WEIGHT = 10;
const GRIP_GAP_RAD = 2 * Math.PI / 180;
const GRIP_LOAD = 0.15;
const LOADED_READINGS = 4;

export type Angles = Record<string, number>;

interface Motion {
    slack: number;
    targets: number[];
}

const isFar = ({ currentValue, actualValue }: JointControlState, lead: number) =>
    actualValue === undefined || Math.abs(currentValue - actualValue) > lead;

const isStill = (angles: number[]) => Math.max(...angles) - Math.min(...angles) < STILL_RAD;
const isGripping = (angles: number[] = []) => angles.length === LOADED_READINGS && isStill(angles);

function heldPose(joints: JointControlState[], grips: Record<string, number[]>): Angles {
    return Object.fromEntries(joints
        .filter((joint) => joint.actualValue !== undefined && isFar(joint, 1.5 * MAX_LEAD_RAD) && !isGripping(grips[joint.name]))
        .map(({ name, actualValue }) => [name, actualValue!]));
}

function startAngle(angle: number, { minValue, maxValue }: JointControlState): number {
    const inside = Math.min(maxValue, Math.max(minValue, angle));
    return Math.abs(inside - angle) <= JUST_OUTSIDE_RAD ? inside : angle;
}

function nextAngle(from: number, step: number, { actualValue, minValue, maxValue }: JointControlState): number {
    const wanted = Math.min(maxValue, Math.max(minValue, from + step));
    const reached = Math.min(actualValue! + MAX_LEAD_RAD, Math.max(actualValue! - MAX_LEAD_RAD, wanted));
    const isInside = reached >= minValue && reached <= maxValue;
    return isInside && (reached - from) * step > 0 ? reached : from;
}

function possibleShare(from: number, step: number, joint: JointControlState): number {
    const wanted = Math.min(joint.maxValue, Math.max(joint.minValue, from + step)) - from;
    return wanted === 0 ? 1 : Math.max(0, (nextAngle(from, step, joint) - from) / wanted);
}

const stoppedAngle = ({ slack, targets }: Motion, measured: number) =>
    measured + targets[targets.length - 1] - targets[0] + slack;

export function jointTarget() {
    let target: Angles | null = null;
    let moving: Record<string, Motion> = {};
    let grips: Record<string, number[]> = {};

    return {
        watchGrips(loaded: string[], joints: JointControlState[]) {
            grips = Object.fromEntries(joints
                .filter(({ name, actualValue }) => loaded.includes(name) && actualValue !== undefined)
                .map(({ name, actualValue }) => [name, [...grips[name] ?? [], actualValue!].slice(-LOADED_READINGS)]));
        },

        hold: (joints: JointControlState[]): Angles => (target ??= heldPose(joints, grips)),

        of: (joint: JointControlState) => startAngle(target?.[joint.name] ?? joint.currentValue, joint),

        advance(speeds: Angles, joints: JointControlState[], seconds: number, stepped: string[] = [], together: string[] = []): Angles | null {
            if (!target && Object.keys(speeds).length === 0) return null;
            target ??= heldPose(joints, grips);
            const from = (joint: JointControlState) => startAngle(target![joint.name] ?? joint.currentValue, joint);
            const share = Math.min(1, ...joints
                .filter(({ name, actualValue }) => together.includes(name) && actualValue !== undefined)
                .map((joint) => possibleShare(from(joint), speeds[joint.name] * seconds, joint)));
            let isChanged = false;
            for (const joint of joints) {
                const { name, currentValue, actualValue } = joint;
                if (actualValue === undefined) continue;
                if (speeds[name]) {
                    const motion = moving[name] ??= { slack: isFar(joint, MAX_LEAD_RAD) ? 0 : (target[name] ?? currentValue) - actualValue, targets: [] };
                    target[name] = nextAngle(from(joint), speeds[name] * seconds * (together.includes(name) ? share : 1), joint);
                    motion.targets = [...motion.targets, target[name]].slice(-TARGETS_ON_THE_WAY);
                } else if (moving[name]) {
                    if (!stepped.includes(name)) target[name] = stoppedAngle(moving[name], actualValue);
                    delete moving[name];
                } else continue;
                isChanged = true;
            }
            return isChanged ? { ...target } : null;
        },

        stop(joints: JointControlState[]): Angles | null {
            const pose = target;
            const stopping = moving;
            target = null;
            moving = {};
            if (!pose || Object.keys(stopping).length === 0) return null;
            for (const { name, actualValue } of joints) {
                if (stopping[name] && actualValue !== undefined) pose[name] = stoppedAngle(stopping[name], actualValue);
            }
            return pose;
        },
    };
}

export const loadedJaws = (actions: ActionInfo[], loads: ReadonlyMap<string, number>): string[] =>
    actions.flatMap(({ joint, released_at }) => (joint && released_at && Math.abs(loads.get(joint) ?? 1) > GRIP_LOAD ? [joint] : []));

const anglesOf = (joints: JointControlState[], goals: Angles, key: 'currentValue' | 'actualValue'): Angles =>
    Object.fromEntries(joints.filter(({ name }) => name in goals).map((joint) => [joint.name, joint[key]!]));

export function triggerGoals() {
    let readings: { goals: Angles; measured: Angles }[] = [];

    return {
        follow(goals: Angles, joints: JointControlState[]): boolean {
            const measured = anglesOf(joints, goals, 'actualValue');
            if (readings.length === 0) readings = [{ goals: anglesOf(joints, goals, 'currentValue'), measured }];
            const last = readings[readings.length - 1].goals;
            readings = [...readings, { goals, measured }].slice(-READINGS_KEPT);
            return Object.keys(goals).some((name) => Math.abs(goals[name] - last[name]) > SAME_GOAL_RAD);
        },

        pressure(actions: ActionInfo[], loads: ReadonlyMap<string, number>): number {
            if (readings.length < READINGS_KEPT) return 0;
            return Math.max(0, ...actions.map(({ joint = '', released_at }) => {
                if (!released_at || !readings.every(({ goals }) => joint in goals)) return 0;
                const load = loads.get(joint);
                const closing = released_at === 'max' ? 1 : -1;
                const recent = load === undefined ? readings : readings.slice(-LOADED_READINGS);
                const angles = recent.map(({ measured }) => measured[joint]);
                const travelled = Math.max(...angles) - Math.min(...angles);
                const gap = Math.min(...recent.map(({ goals }, i) => closing * (angles[i] - goals[joint])));
                if (load !== undefined) {
                    return gap > GRIP_GAP_RAD && travelled < STILL_RAD ? Math.min(1, (Math.abs(load) - GRIP_LOAD) / (1 - GRIP_LOAD)) : 0;
                }
                return Math.min(1, (gap - TRAVEL_WEIGHT * travelled - FREE_GAP_RAD) / (FULL_GAP_RAD - FREE_GAP_RAD));
            }));
        },

        stop(joints: JointControlState[], isLifted = false): Angles {
            const recent = readings.slice(-LOADED_READINGS);
            const last = readings.at(-1);
            readings = [];
            if (!last) return {};
            if (isLifted) return last.goals;
            const [{ goals }] = recent;
            const measured = anglesOf(joints, goals, 'actualValue');
            return Object.fromEntries(Object.entries(measured).map(([name, angle]) =>
                [name, isStill([...recent.map((reading) => reading.measured[name]), angle]) ? goals[name] : angle]));
        },
    };
}
