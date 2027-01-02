/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { axisOf, type ActionInfo, type Controls } from './bindings.ts';
import { axisName, buttonName, type ControllerProfile } from './controllers.ts';

interface Inputs { buttons?: number[]; axes?: number[] }

export const actionsOf = (actions: ActionInfo[], controls: Controls, { buttons = [], axes = [] }: Inputs) => actions
    .filter(({ action, input }) => (input === 'button'
        ? buttons.some((index) => controls[action] === index)
        : axes.some((index) => axisOf(controls, action)?.axis === index)))
    .map(({ label }) => label).join(', ');

/** What one part of the gamepad does, such as "RB: Deadman". */
export function inputHint(profile: ControllerProfile, actions: ActionInfo[], controls: Controls, { buttons = [], axes = [] }: Inputs, name?: string): string {
    const bound = [
        ...buttons.flatMap((index) => actions
            .filter(({ action, input }) => input === 'button' && controls[action] === index)
            .map(({ label }) => `${buttonName(profile, index)}: ${label}`)),
        ...axes.flatMap((index) => actions
            .filter(({ action, input }) => input === 'axis' && axisOf(controls, action)?.axis === index)
            .map(({ label }) => `${axisName(profile, index)}: ${label}`)),
    ];
    if (bound.length) return bound.join(', ');
    return `${name ?? (buttons.length ? buttonName(profile, buttons[0]) : axisName(profile, axes[0]))}: not used`;
}
