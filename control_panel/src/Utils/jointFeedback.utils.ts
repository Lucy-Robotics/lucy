/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { JointControlState } from '../Constants/robotTypes.ts';
import { ANGLE_NOISE_RAD } from './servoNoise.ts';

const FEEDBACK_EPSILON_RAD = ANGLE_NOISE_RAD;
const LARGEST_SAG_RAD = 0.05;

export function withEncoderFeedback(
    joint: JointControlState,
    actual: number,
    { nobodyControls }: { nobodyControls: boolean },
): JointControlState {
    const isFirstFeedback = joint.actualValue === undefined;
    const followEncoder = nobodyControls || isFirstFeedback;
    const encoderMoved = isFirstFeedback || Math.abs(actual - joint.actualValue!) >= FEEDBACK_EPSILON_RAD;
    const sliderLags = followEncoder && Math.abs(actual - joint.currentValue) >= FEEDBACK_EPSILON_RAD;
    if (!encoderMoved && !sliderLags) return joint;

    return {
        ...joint,
        actualValue: actual,
        ...(followEncoder && { currentValue: actual, targetValue: actual }),
    };
}

export function withJointsEncoderFeedback(
    joints: JointControlState[],
    actuals: ReadonlyMap<string, number>,
    { nobodyControls, tripped }: { nobodyControls: boolean; tripped: ReadonlySet<string> },
): JointControlState[] {
    let changed = false;
    const next = joints.map((joint) => {
        const actual = actuals.get(joint.name);
        if (actual === undefined) return joint;
        const updated = withEncoderFeedback(joint, actual, { nobodyControls: nobodyControls || tripped.has(joint.name) });
        if (updated !== joint) changed = true;
        return updated;
    });
    return changed ? next : joints;
}

export function withSlidersWhereTheArmIs(joints: JointControlState[], actuals: ReadonlyMap<string, number>): JointControlState[] {
    return joints.map((joint) => {
        const actual = actuals.get(joint.name);
        const isThere = actual === undefined || Math.abs(actual - joint.currentValue) <= LARGEST_SAG_RAD;
        return isThere ? joint : { ...joint, currentValue: actual, targetValue: actual };
    });
}
