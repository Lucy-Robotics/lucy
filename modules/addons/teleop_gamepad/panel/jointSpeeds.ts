/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { JointControlState } from '@panel/Constants/robotTypes.ts';
import { axisOf, type ActionInfo, type Controls, type JoyState } from './bindings.ts';
import type { Angles } from './jointTarget.ts';

const CURVE = 1.5;
const SLOWEST_SCALE = 0.2;
const FINE_SCALE = 0.1;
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

export function jointSpeeds(joy: JoyState, controls: Controls, actions: ActionInfo[], fine = false, speedScale = 1): Record<string, number> {
    const scale = (1 - pulled(joy, controls, 'slow') * (1 - SLOWEST_SCALE)) * (fine ? FINE_SCALE : 1) * speedScale * DEGREE;
    const speeds: Record<string, number> = {};
    for (const info of actions) {
        if (!info.joint || !info.degrees_per_s) continue;
        speeds[info.joint] = (speeds[info.joint] ?? 0) + push(joy, controls, info) * info.degrees_per_s * scale;
    }
    return Object.fromEntries(Object.entries(speeds).filter(([, speed]) => speed !== 0));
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
