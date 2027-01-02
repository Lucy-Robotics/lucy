/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export interface AxisBinding {
    axis: number;
    invert: boolean;
    deadzone: number;
}

export interface Controls {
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
}

export type ButtonAction = 'deadman' | 'boost' | 'speed_up' | 'speed_down' | 'stop' | 'navigation_toggle';
export type AxisAction = 'throttle' | 'reverse' | 'steering';
export type Action = ButtonAction | AxisAction;

export interface ActionInfo {
    action: Action;
    label: string;
    hint: string;
}

export const BUTTON_ACTIONS: ActionInfo[] = [
    { action: 'deadman', label: 'Deadman', hint: 'Hold to drive. Required.' },
    { action: 'boost', label: 'Boost', hint: 'Top speed until the throttle is released.' },
    { action: 'stop', label: 'Stop', hint: 'Stops the car and navigation. Release the deadman to drive again.' },
    { action: 'speed_up', label: 'Speed up', hint: 'Max speed up by a tenth of the top speed.' },
    { action: 'speed_down', label: 'Speed down', hint: 'Max speed down by a tenth of the top speed.' },
    { action: 'navigation_toggle', label: 'Navigation on/off', hint: 'Needs the navigation addon.' },
];

export const AXIS_ACTIONS: ActionInfo[] = [
    { action: 'throttle', label: 'Throttle', hint: 'Forward: a trigger, or a stick when Reverse is unbound.' },
    { action: 'reverse', label: 'Reverse', hint: 'Backward, on the other trigger.' },
    { action: 'steering', label: 'Steering', hint: 'Left and right.' },
];

export const isAxisAction = (action: Action): action is AxisAction =>
    AXIS_ACTIONS.some((info) => info.action === action);

export const actionLabel = (action: Action) =>
    [...BUTTON_ACTIONS, ...AXIS_ACTIONS].find((info) => info.action === action)!.label;

export interface BindResult {
    controls: Controls;
    /** Shown to the user: what was swapped or why nothing changed. */
    message?: string;
}

export function bindButton(controls: Controls, action: ButtonAction, index: number): BindResult {
    const other = BUTTON_ACTIONS.map(({ action: a }) => a as ButtonAction)
        .find((a) => a !== action && controls[a] === index);
    if (!other) return { controls: { ...controls, [action]: index } };
    const freed = controls[action];
    if (other === 'deadman' && freed === null) {
        return { controls, message: `That button is the deadman: rebind the deadman first.` };
    }
    return {
        controls: { ...controls, [action]: index, [other]: freed },
        message: `${actionLabel(other)} ${freed === null ? 'is now unbound' : 'took the previous button'}.`,
    };
}

export function unbindButton(controls: Controls, action: ButtonAction): Controls {
    return action === 'deadman' ? controls : { ...controls, [action]: null };
}

const NEW_AXIS = { invert: false, deadzone: 0.08 };

export function bindAxis(controls: Controls, action: AxisAction, axis: number): BindResult {
    const next = { ...controls, [action]: { ...(controls[action] ?? NEW_AXIS), axis } };
    const other = AXIS_ACTIONS.map((info) => info.action as AxisAction)
        .find((a) => a !== action && controls[a]?.axis === axis);
    if (!other) return { controls: next };
    const freed = controls[action];
    if (!freed) return { controls, message: `${actionLabel(other)} already uses that axis: rebind it first.` };
    return {
        controls: { ...next, [other]: { ...controls[other]!, axis: freed.axis } },
        message: `${actionLabel(other)} took the previous axis.`,
    };
}

export interface JoyState {
    axes: number[];
    buttons: number[];
}

const AXIS_MOVED = 0.6;

/** The input pressed or moved since `baseline`, lowest index first. */
export function capturedInput(kind: 'button' | 'axis', baseline: JoyState, joy: JoyState): number | null {
    const index = kind === 'button'
        ? joy.buttons.findIndex((value, i) => value && !baseline.buttons[i])
        : joy.axes.findIndex((value, i) => Math.abs(value - (baseline.axes[i] ?? 0)) > AXIS_MOVED);
    return index < 0 ? null : index;
}
