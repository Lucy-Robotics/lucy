/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { JointControlState } from '@panel/Constants/robotTypes.ts';

export const MAX_LEAD_RAD = 10 * Math.PI / 180;
const TARGETS_ON_THE_WAY = 3;
const SAMPLES_KEPT = 5;
const STILL_RAD = Math.PI / 180;

export type Angles = Record<string, number>;

interface Motion {
    slack: number;
    recent: { target: number; measured: number }[];
}

const isFar = ({ currentValue, actualValue }: JointControlState, lead: number) =>
    actualValue === undefined || Math.abs(currentValue - actualValue) > lead;

function heldPose(joints: JointControlState[]): Angles {
    return Object.fromEntries(joints
        .filter((joint) => joint.actualValue !== undefined && isFar(joint, 1.5 * MAX_LEAD_RAD))
        .map(({ name, actualValue }) => [name, actualValue!]));
}

function nextAngle(from: number, step: number, { actualValue, minValue, maxValue }: JointControlState): number {
    const wanted = Math.min(maxValue, Math.max(minValue, from + step));
    const reached = Math.min(actualValue! + MAX_LEAD_RAD, Math.max(actualValue! - MAX_LEAD_RAD, wanted));
    const isInside = reached >= minValue && reached <= maxValue;
    return isInside && (reached - from) * step > 0 ? reached : from;
}

function stoppedAngle({ slack, recent }: Motion, measured: number, grips: boolean): number {
    const { target } = recent[recent.length - 1];
    if (grips && Math.abs(measured - recent[0].measured) < STILL_RAD) return target;
    const movedSinceMeasured = target - recent[Math.max(0, recent.length - TARGETS_ON_THE_WAY)].target;
    return measured + movedSinceMeasured + (grips ? 0 : slack);
}

export function jointTarget() {
    let target: Angles | null = null;
    let moving: Record<string, Motion> = {};

    return {
        of: ({ name, currentValue }: JointControlState) => target?.[name] ?? currentValue,

        advance(speeds: Angles, joints: JointControlState[], seconds: number, gripping: ReadonlySet<string>): Angles | null {
            if (!target && Object.keys(speeds).length === 0) return null;
            target ??= heldPose(joints);
            let isChanged = false;
            for (const joint of joints) {
                const { name, currentValue, actualValue } = joint;
                if (actualValue === undefined) continue;
                if (speeds[name]) {
                    const motion = moving[name] ??= { slack: isFar(joint, MAX_LEAD_RAD) ? 0 : (target[name] ?? currentValue) - actualValue, recent: [] };
                    target[name] = nextAngle(target[name] ?? currentValue, speeds[name] * seconds, joint);
                    motion.recent = [...motion.recent, { target: target[name], measured: actualValue }].slice(-SAMPLES_KEPT);
                } else if (moving[name]) {
                    if (!gripping.has(name)) target[name] = stoppedAngle(moving[name], actualValue, false);
                    delete moving[name];
                } else continue;
                isChanged = true;
            }
            return isChanged ? { ...target } : null;
        },

        stop(joints: JointControlState[], gripping: ReadonlySet<string>): Angles | null {
            const pose = target;
            const stopping = moving;
            target = null;
            moving = {};
            if (!pose || Object.keys(stopping).length === 0) return null;
            for (const { name, actualValue } of joints) {
                if (stopping[name] && actualValue !== undefined) pose[name] = stoppedAngle(stopping[name], actualValue, gripping.has(name));
            }
            return pose;
        },
    };
}
