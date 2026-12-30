/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { actionLabel, AXIS_ACTIONS, BUTTON_ACTIONS, type AxisAction, type ButtonAction, type Controls } from './bindings.ts';
import { axisName, buttonName, type ControllerProfile } from './controllers.ts';

interface Inputs { buttons?: number[]; axes?: number[] }

export const actionsOf = (controls: Controls, { buttons = [], axes = [] }: Inputs) => [
    ...BUTTON_ACTIONS.filter(({ action }) => buttons.includes(controls[action as ButtonAction] ?? -1)),
    ...AXIS_ACTIONS.filter(({ action }) => axes.includes(controls[action as AxisAction]?.axis ?? -1)),
].map(({ label }) => label).join(', ');

/** What one part of the gamepad does, such as "RB: Deadman". */
export function inputHint(profile: ControllerProfile, controls: Controls, { buttons = [], axes = [] }: Inputs, name?: string): string {
    const bound = [
        ...buttons.flatMap((index) => BUTTON_ACTIONS
            .filter(({ action }) => controls[action as ButtonAction] === index)
            .map(({ action }) => `${buttonName(profile, index)}: ${actionLabel(action)}`)),
        ...axes.flatMap((index) => AXIS_ACTIONS
            .filter(({ action }) => controls[action as AxisAction]?.axis === index)
            .map(({ action }) => `${axisName(profile, index)}: ${actionLabel(action)}`)),
    ];
    if (bound.length) return bound.join(', ');
    return `${name ?? (buttons.length ? buttonName(profile, buttons[0]) : axisName(profile, axes[0]))}: not used`;
}
