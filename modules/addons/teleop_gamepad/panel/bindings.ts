/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export interface AxisBinding {
    axis: number;
    invert: boolean;
    deadzone: number;
}

export type Binding = number | AxisBinding | null;
export type Controls = Record<string, Binding>;

export interface ActionInfo {
    action: string;
    input: 'button' | 'axis';
    label: string;
    hint: string;
    required?: boolean;
    joint?: string;
    degrees_per_s?: number;
    released_at?: 'min' | 'max';
    along?: 'x' | 'y' | 'z';
    mm_per_s?: number;
    step_mm?: number;
}

export const axisOf = (controls: Controls, action: string) => controls[action] as AxisBinding | null;

export interface BindResult {
    controls: Controls;
    /** Shown to the user: what was swapped or why nothing changed. */
    message?: string;
}

export function bindButton(controls: Controls, actions: ActionInfo[], action: string, index: number): BindResult {
    const other = actions.find((info) => info.input === 'button' && info.action !== action && controls[info.action] === index);
    if (!other) return { controls: { ...controls, [action]: index } };
    const freed = controls[action];
    if (other.required && freed === null) {
        return { controls, message: `That button is ${other.label}: rebind it first.` };
    }
    return {
        controls: { ...controls, [action]: index, [other.action]: freed },
        message: `${other.label} ${freed === null ? 'is now unbound' : 'took the previous button'}.`,
    };
}

const NEW_AXIS = { invert: false, deadzone: 0.08 };

export function bindAxis(controls: Controls, actions: ActionInfo[], action: string, axis: number): BindResult {
    const freed = axisOf(controls, action);
    const next = { ...controls, [action]: { ...(freed ?? NEW_AXIS), axis } };
    const other = actions.find((info) => info.input === 'axis' && info.action !== action && axisOf(controls, info.action)?.axis === axis);
    if (!other) return { controls: next };
    if (!freed) return { controls, message: `${other.label} already uses that axis: rebind it first.` };
    return {
        controls: { ...next, [other.action]: { ...axisOf(controls, other.action)!, axis: freed.axis } },
        message: `${other.label} took the previous axis.`,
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
