/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Vector3 } from 'three';
import type { JointControlState } from '@panel/Constants/robotTypes.ts';
import { axisOf, type ActionInfo, type Controls, type JoyState } from './bindings.ts';

const CURVE = 1.5;
const SLOWEST_SCALE = 0.2;
const FINE_SCALE = 0.1;
const RELEASE_SCALE = 0.25;
const REACHED_RAD = 1e-3;
const MET_RAD = Math.PI / 180;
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
        if (!info.joint || !info.degrees_per_s || info.released_at) continue;
        speeds[info.joint] = (speeds[info.joint] ?? 0) + push(joy, controls, info) * info.degrees_per_s * scale;
    }
    return Object.fromEntries(Object.entries(speeds).filter(([, speed]) => speed !== 0));
}

export function gripperVelocity(
    joy: JoyState, previous: JoyState | null, controls: Controls, actions: ActionInfo[], seconds: number, fine = false, speedScale = 1,
): { velocity: Vector3; isStep: boolean } {
    const velocity = new Vector3();
    const step = new Vector3();
    const scale = pace(joy, controls, fine, speedScale) / 1000;
    for (const info of actions) {
        if (!info.along) continue;
        velocity[info.along] += push(joy, controls, info) * (info.mm_per_s ?? 0) * scale;
        if (info.step_mm && isHeld(joy, controls, info.action) && !isHeld(previous, controls, info.action)) {
            step[info.along] += info.step_mm * (fine ? FINE_SCALE : 1) / 1000 / Math.max(seconds, REACHED_RAD);
        }
    }
    return { velocity: velocity.add(step), isStep: step.lengthSq() > 0 };
}

export function triggerSpeeds(
    joy: JoyState, controls: Controls, actions: ActionInfo[], joints: JointControlState[],
    targetOf: (joint: JointControlState) => number, met: Set<string>, seconds: number,
): Record<string, number> {
    const speeds: Record<string, number> = {};
    for (const info of actions) {
        const joint = joints.find(({ name }) => name === info.joint);
        if (!joint || !info.released_at || !info.degrees_per_s || !axisOf(controls, info.action)) continue;
        const [released, pressed] = info.released_at === 'max' ? [joint.maxValue, joint.minValue] : [joint.minValue, joint.maxValue];
        const distance = released + pulled(joy, controls, info.action) * (pressed - released) - targetOf(joint);
        if (Math.abs(distance) < MET_RAD || distance * (pressed - released) > 0) met.add(joint.name);
        if (Math.abs(distance) < REACHED_RAD) continue;
        const fastest = info.degrees_per_s * DEGREE * (met.has(joint.name) ? 1 : RELEASE_SCALE);
        speeds[joint.name] = Math.sign(distance) * Math.min(fastest, Math.abs(distance) / Math.max(seconds, REACHED_RAD));
    }
    return speeds;
}
