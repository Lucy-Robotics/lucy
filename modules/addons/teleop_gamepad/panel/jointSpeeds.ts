/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { axisOf, type ActionInfo, type Controls, type JoyState } from './bindings.ts';

const CURVE = 1.5;
const SLOW_SCALE = 0.2;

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

export function jointSpeeds(joy: JoyState, controls: Controls, actions: ActionInfo[]): Record<string, number> {
    const scale = (isHeld(joy, controls, 'slow') ? SLOW_SCALE : 1) * Math.PI / 180;
    const speeds: Record<string, number> = {};
    for (const info of actions) {
        if (!info.joint || !info.degrees_per_s) continue;
        speeds[info.joint] = (speeds[info.joint] ?? 0) + push(joy, controls, info) * info.degrees_per_s * scale;
    }
    return Object.fromEntries(Object.entries(speeds).filter(([, speed]) => speed !== 0));
}
