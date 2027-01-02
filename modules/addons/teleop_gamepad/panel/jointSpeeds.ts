/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Vector3 } from 'three';
import type { JointControlState } from '@panel/Constants/robotTypes.ts';
import { axisOf, type ActionInfo, type Controls, type JoyState } from './bindings.ts';
import type { Angles } from './jointTarget.ts';

const CURVE = 1.5;
const SLOWEST_SCALE = 0.2;
const FINE_SCALE = 0.1;
const STEP_M_PER_S = 0.1;
const DEGREE = Math.PI / 180;

export const isHeld = (joy: JoyState | null, controls: Controls, action: string) =>
    !!joy?.buttons[controls[action] as number];

function push(joy: JoyState, controls: Controls, { action, input }: ActionInfo): number {
    if (input === 'button') return Number(isHeld(joy, controls, action));
    const binding = axisOf(controls, action);
    if (!binding) return 0;
    const value = joy.axes[binding.axis] ?? 0;
    const past = Math.min(1, (Math.abs(value) - binding.deadzone) / (1 - binding.deadzone));
    return past <= 0 ? 0 : Math.sign(value) * (binding.invert ? -1 : 1) * past ** CURVE;
}

function pulled(joy: JoyState, controls: Controls, action: string): number {
    const binding = axisOf(controls, action);
    if (!binding) return 0;
    const value = (joy.axes[binding.axis] ?? 0) * (binding.invert ? 1 : -1);
    return Math.min(1, Math.max(0, (value - binding.deadzone) / (1 - binding.deadzone)));
}

const pace = (joy: JoyState, controls: Controls, fine: boolean, speedScale: number) =>
    (1 - pulled(joy, controls, 'slow') * (1 - SLOWEST_SCALE)) * (fine ? FINE_SCALE : 1) * speedScale;

export function jointSpeeds(joy: JoyState, controls: Controls, actions: ActionInfo[], fine = false, speedScale = 1): Record<string, number> {
    const scale = pace(joy, controls, fine, speedScale) * DEGREE;
    const speeds: Record<string, number> = {};
    for (const info of actions) {
        if (!info.joint || !info.degrees_per_s) continue;
        speeds[info.joint] = (speeds[info.joint] ?? 0) + push(joy, controls, info) * info.degrees_per_s * scale;
    }
    return Object.fromEntries(Object.entries(speeds).filter(([, speed]) => speed !== 0));
}

export function gripperVelocity(
    joy: JoyState, previous: JoyState | null, controls: Controls, actions: ActionInfo[], fine = false, speedScale = 1,
): { velocity: Vector3; step: Vector3 } {
    const velocity = new Vector3();
    const step = new Vector3();
    const scale = pace(joy, controls, fine, speedScale) / 1000;
    for (const info of actions) {
        if (!info.along) continue;
        velocity[info.along] += push(joy, controls, info) * (info.mm_per_s ?? 0) * scale;
        if (info.step_mm && isHeld(joy, controls, info.action) && !isHeld(previous, controls, info.action)) {
            step[info.along] += info.step_mm * (fine ? FINE_SCALE : 1) / 1000;
        }
    }
    return { velocity, step };
}

export function pacedSteps() {
    const left = new Vector3();

    return {
        velocity(step: Vector3, seconds: number): Vector3 {
            const now = left.add(step).clone().clampLength(0, STEP_M_PER_S * seconds);
            left.sub(now);
            return now.lengthSq() > 0 ? now.divideScalar(seconds) : now;
        },
        drop: () => { left.set(0, 0, 0); },
    };
}

export function triggerAngles(joy: JoyState, controls: Controls, actions: ActionInfo[], joints: JointControlState[]): Angles {
    return Object.fromEntries(actions.flatMap((info) => {
        const joint = joints.find(({ name }) => name === info.joint);
        if (joint?.actualValue === undefined || !info.released_at || !axisOf(controls, info.action)) return [];
        const { minValue, maxValue } = joint;
        const [released, pressed] = info.released_at === 'max' ? [maxValue, minValue] : [minValue, maxValue];
        return [[joint.name, released + pulled(joy, controls, info.action) * (pressed - released)]];
    }));
}

export interface JawGoal {
    closed: number;
    deadzone: number;
}

export function jawGoals(controls: Controls, actions: ActionInfo[], joints: JointControlState[]): Record<number, JawGoal> {
    return Object.fromEntries(actions.flatMap((info) => {
        const joint = joints.find(({ name }) => name === info.joint);
        const binding = axisOf(controls, info.action);
        if (!joint || !(joint.maxValue > joint.minValue) || !info.released_at || !binding) return [];
        const raised = Math.min(1, Math.max(0, (joint.currentValue - joint.minValue) / (joint.maxValue - joint.minValue)));
        return [[binding.axis, { closed: info.released_at === 'max' ? 1 - raised : raised, deadzone: binding.deadzone }]];
    }));
}
