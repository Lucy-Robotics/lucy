/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { AxisBinding, Controls, JoyState } from './bindings.ts';

export interface DriveFractions {
    /** Forward positive, -1 to 1. */
    throttle: number;
    /** Left positive, like the car's steering angle, -1 to 1. */
    steering: number;
}

// Rest values in joy_node order: triggers rest at 1.
const REST_AXES = [0, 0, 1, 0, 0, 1, 0, 0];

/** What joy_node reads on a trigger pulled from 0 to 1. */
const triggerAxis = (binding: AxisBinding, pulled: number) => (binding.invert ? 2 * pulled - 1 : 1 - 2 * pulled);

function emptyJoy(controls: Controls): JoyState {
    const { throttle, reverse, steering } = controls;
    const axes = [...REST_AXES];
    while (axes.length <= Math.max(throttle.axis, steering.axis, reverse?.axis ?? 0)) axes.push(0);
    if (reverse) for (const binding of [throttle, reverse]) axes[binding.axis] = triggerAxis(binding, 0);
    return { axes, buttons: Array(Math.max(11, controls.deadman + 1)).fill(0) };
}

/** A Joy message the node reads as the deadman held with these fractions, whatever the mapping. */
export function joyFromFractions(controls: Controls, { throttle, steering }: DriveFractions): JoyState {
    const joy = emptyJoy(controls);
    joy.buttons[controls.deadman] = 1;
    if (controls.reverse) {
        joy.axes[controls.throttle.axis] = triggerAxis(controls.throttle, Math.max(0, throttle));
        joy.axes[controls.reverse.axis] = triggerAxis(controls.reverse, Math.max(0, -throttle));
    } else {
        joy.axes[controls.throttle.axis] = controls.throttle.invert ? -throttle : throttle;
    }
    joy.axes[controls.steering.axis] = controls.steering.invert ? -steering : steering;
    return joy;
}

export const releasedJoy = (controls: Controls): JoyState => emptyJoy(controls);

export interface DriveLimits {
    max_speed: number;
    max_reverse: number;
    boost_speed: number;
    max_steering: number;
    speed_scale: number;
}

const clamp = (value: number, low: number) => Math.max(low, Math.min(1, value));

/** Where the throttle and the steering stand in this Joy message, deadman or not. */
export function fractionsFromJoy(joy: JoyState, controls: Controls): DriveFractions {
    const stick = (binding: AxisBinding) => {
        const value = clamp(joy.axes[binding.axis] ?? 0, -1);
        if (Math.abs(value) < binding.deadzone) return 0;
        return binding.invert ? -value : value;
    };
    const trigger = (binding: AxisBinding) => {
        const value = joy.axes[binding.axis] ?? triggerAxis(binding, 0);
        const pulled = (binding.invert ? 1 + value : 1 - value) / 2;
        return pulled < binding.deadzone ? 0 : Math.min(1, pulled);
    };
    const throttle = controls.reverse
        ? trigger(controls.throttle) - trigger(controls.reverse)
        : stick(controls.throttle);
    return { throttle, steering: stick(controls.steering) };
}

/** What the node drives for this Joy message, as its command_from_axes; the node says when it boosts. */
export function commandFromJoy(joy: JoyState, controls: Controls, limits: DriveLimits, boosting = false) {
    if (!joy.buttons[controls.deadman]) return { speed: 0, steering: 0 };
    const { throttle, steering } = fractionsFromJoy(joy, controls);
    const scale = clamp(limits.speed_scale, 0);
    const forward = limits.max_speed * scale;
    const speed = throttle * (throttle > 0 ? forward : Math.min(limits.max_reverse, forward));
    return {
        speed: boosting ? limits.boost_speed * scale : speed,
        steering: steering * limits.max_steering,
    };
}
