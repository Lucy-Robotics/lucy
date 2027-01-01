/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { JointControlState } from '@panel/Constants/robotTypes.ts';

export const MAX_LEAD_RAD = 10 * Math.PI / 180;

export type Angles = Record<string, number>;

const isFar = (angle: number, { actualValue }: JointControlState) =>
    actualValue === undefined || Math.abs(angle - actualValue) > MAX_LEAD_RAD;

export function heldPose(joints: JointControlState[]): Angles {
    return Object.fromEntries(joints
        .filter((joint) => joint.actualValue !== undefined && isFar(joint.currentValue, joint))
        .map(({ name, actualValue }) => [name, actualValue!]));
}

export function advanced(target: Angles, speeds: Angles, joints: JointControlState[], seconds: number): Angles {
    const next = { ...target };
    for (const joint of joints) {
        const { name, currentValue, minValue, maxValue } = joint;
        if (!speeds[name]) continue;
        const angle = Math.min(maxValue, Math.max(minValue, (target[name] ?? currentValue) + speeds[name] * seconds));
        if (!isFar(angle, joint)) next[name] = angle;
    }
    return next;
}

export function slackOf(joints: JointControlState[]): Angles {
    return Object.fromEntries(joints
        .filter((joint) => !isFar(joint.currentValue, joint))
        .map(({ name, currentValue, actualValue }) => [name, currentValue - actualValue!]));
}

export function stopPose(recent: Angles[], slack: Angles, joints: JointControlState[]): Angles {
    const target = recent[recent.length - 1];
    return Object.fromEntries(joints
        .filter(({ name, actualValue }) => name in target && actualValue !== undefined)
        .map(({ name, actualValue }) => {
            const movedSinceMeasured = target[name] - (recent[0][name] ?? target[name]);
            return [name, actualValue! + movedSinceMeasured + (slack[name] ?? 0)];
        }));
}
