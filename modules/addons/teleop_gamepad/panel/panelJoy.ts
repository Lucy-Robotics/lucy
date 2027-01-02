/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { AxisBinding, JoyState } from './bindings.ts';

export type DriveControls = {
    deadman: number;
    throttle: AxisBinding;
    steering: AxisBinding;
    /** Bound: throttle and reverse are triggers. Null: the throttle is a stick, down is backward. */
    reverse: AxisBinding | null;
    boost: number | null;
    speed_up: number | null;
    speed_down: number | null;
    stop: number | null;
    navigation_toggle: number | null;
};

export interface DriveFractions {
    /** Forward positive, -1 to 1. */
    throttle: number;
    /** Left positive, like the car's steering angle, -1 to 1. */
    steering: number;
}

const AXES = 6;

/** What game_controller_node reads on a trigger pulled from 0 to 1. */
export const triggerAxis = (binding: Pick<AxisBinding, 'invert'>, pulled: number) => (binding.invert ? pulled : 0 - pulled);

function emptyJoy(controls: DriveControls): JoyState {
    const { throttle, reverse, steering } = controls;
    const axes = Math.max(AXES, 1 + Math.max(throttle.axis, steering.axis, reverse?.axis ?? 0));
    return { axes: Array(axes).fill(0), buttons: Array(Math.max(11, controls.deadman + 1)).fill(0) };
}

/** A Joy message the node reads as the deadman held with these fractions, whatever the mapping. */
export function joyFromFractions(controls: DriveControls, { throttle, steering }: DriveFractions): JoyState {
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

export const releasedJoy = (controls: DriveControls): JoyState => emptyJoy(controls);

export interface DriveLimits {
    max_speed: number;
    max_reverse: number;
    boost_speed: number;
    max_steering: number;
    speed_scale: number;
}

const clamp = (value: number, low: number) => Math.max(low, Math.min(1, value));

/** Where the throttle and the steering stand in this Joy message, deadman or not. */
export function fractionsFromJoy(joy: JoyState, controls: DriveControls): DriveFractions {
    const stick = (binding: AxisBinding) => {
        const value = clamp(joy.axes[binding.axis] ?? 0, -1);
        if (Math.abs(value) < binding.deadzone) return 0;
        return binding.invert ? -value : value;
    };
    const trigger = (binding: AxisBinding) => {
        const value = joy.axes[binding.axis] ?? 0;
        const pulled = binding.invert ? value : 0 - value;
        return pulled < binding.deadzone ? 0 : Math.min(1, pulled);
    };
    const throttle = controls.reverse
        ? trigger(controls.throttle) - trigger(controls.reverse)
        : stick(controls.throttle);
    return { throttle, steering: stick(controls.steering) };
}

/** What the node drives for this Joy message, as its command_from_axes; the node says when it boosts. */
export function commandFromJoy(joy: JoyState, controls: DriveControls, limits: DriveLimits, boosting = false) {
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
